"""Windows Built-in WinRT OCR Helper for NAC Topology Understanding Engine.

Uses Windows.Media.Ocr.OcrEngine via PowerShell (no external binaries required)
to extract text lines and bounding boxes from uploaded topology diagrams.
"""
import os
import subprocess
import tempfile
from pathlib import Path
from typing import List

import cv2
import numpy as np

from app.core.logging import logger
from app.topology.understanding import OCRTextBox

_PS_OCR_SCRIPT = r"""
param([string]$ImgPath)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime] | Out-Null
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Await($WinRtTask, $ResultType) {
    $netTask = $asTaskGeneric.MakeGenericMethod($ResultType).Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($ImgPath)) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$ocr = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
$res = Await ($ocr.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
foreach ($line in $res.Lines) {
    $minX = [int](($line.Words | ForEach-Object { $_.BoundingRect.X } | Measure-Object -Minimum).Minimum)
    $minY = [int](($line.Words | ForEach-Object { $_.BoundingRect.Y } | Measure-Object -Minimum).Minimum)
    $maxX = [int](($line.Words | ForEach-Object { $_.BoundingRect.X + $_.BoundingRect.Width } | Measure-Object -Maximum).Maximum)
    $maxY = [int](($line.Words | ForEach-Object { $_.BoundingRect.Y + $_.BoundingRect.Height } | Measure-Object -Maximum).Maximum)
    Write-Output "$minX,$minY,$($maxX - $minX),$($maxY - $minY)|$($line.Text)"
}
"""


def windows_ocr_extract(image_bytes: bytes) -> List[OCRTextBox]:
    """Extract OCR text bounding boxes from PNG/JPEG bytes using Windows WinRT OCR."""
    if os.name != "nt" or not image_bytes:
        return []

    tmp_img = None
    tmp_ps1 = None
    scale = 1.0
    try:
        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        mat = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if mat is not None and mat.shape[1] < 1400:
            scale = 2.0
            mat = cv2.resize(mat, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
            ok, enc = cv2.imencode(".png", mat)
            if ok:
                image_bytes = enc.tobytes()

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f_img:
            f_img.write(image_bytes)
            tmp_img = Path(f_img.name)

        with tempfile.NamedTemporaryFile(suffix=".ps1", mode="w", encoding="utf-8", delete=False) as f_ps:
            f_ps.write(_PS_OCR_SCRIPT)
            tmp_ps1 = Path(f_ps.name)

        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(tmp_ps1), "-ImgPath", str(tmp_img)],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if proc.returncode != 0:
            logger.debug("Windows OCR returned non-zero (%d): %s", proc.returncode, proc.stderr.strip())
            return []

        boxes: List[OCRTextBox] = []
        for raw_line in proc.stdout.splitlines():
            line = raw_line.strip()
            if "|" not in line:
                continue
            coords_str, text = line.split("|", 1)
            parts = coords_str.split(",")
            if len(parts) == 4 and text.strip():
                boxes.append(
                    OCRTextBox(
                        text=text.strip(),
                        x=float(parts[0]) / scale,
                        y=float(parts[1]) / scale,
                        w=float(parts[2]) / scale,
                        h=float(parts[3]) / scale,
                    )
                )
        return boxes
    except Exception as exc:
        logger.debug("Windows OCR extraction failed: %s", exc)
        return []
    finally:
        for p in (tmp_img, tmp_ps1):
            if p and p.exists():
                try:
                    p.unlink(missing_ok=True)
                except OSError:
                    pass
