import pytesseract
import logging
import os
from PIL import Image
import io
import base64
from typing import Optional

class OCREngine:
    """
    Extracts text from images using Tesseract (local) or AI (cloud fallback).
    """
    
    def __init__(self, tesseract_path: Optional[str] = None):
        if tesseract_path:
            pytesseract.pytesseract.tesseract_cmd = tesseract_path
        elif os.path.exists(r"C:\Program Files\Tesseract-OCR\tesseract.exe"):
            pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

    def extract_text(self, image: Image.Image) -> str:
        """Extracts all text from a PIL Image."""
        try:
            return pytesseract.image_to_string(image).strip()
        except Exception as e:
            logging.debug(f"OCR: Tesseract failed: {e}. Falling back to visual description.")
            return ""

    def extract_region(self, image: Image.Image, region: tuple) -> str:
        """Extracts text from a specific region (x1, y1, x2, y2)."""
        try:
            cropped = image.crop(region)
            return pytesseract.image_to_string(cropped).strip()
        except Exception as e:
            logging.error(f"OCR Region Error: {e}")
            return ""

    @staticmethod
    def b64_to_image(b64_str: str) -> Image.Image:
        """Converts base64 string to PIL Image."""
        img_data = base64.b64decode(b64_str)
        return Image.open(io.BytesIO(img_data))
