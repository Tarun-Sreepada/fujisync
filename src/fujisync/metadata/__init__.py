"""EXIF + Fujifilm MakerNote reading (JPEG and RAF), no external dependencies."""
from fujisync.metadata.exif import read, shutter_str

__all__ = ["read", "shutter_str"]
