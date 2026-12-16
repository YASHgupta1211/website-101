import unittest
from io import BytesIO

from PIL import Image

from app.services.uploads import normalize_image_bytes


def jpeg_with_orientation(orientation: int) -> bytes:
    image = Image.new('RGB', (40, 20), 'white')
    exif = Image.Exif()
    exif[274] = orientation
    output = BytesIO()
    image.save(output, 'JPEG', exif=exif)
    return output.getvalue()


class UploadOrientationTests(unittest.TestCase):
    def test_rotated_phone_photo_is_stored_upright(self):
        for orientation in (6, 8):
            with self.subTest(orientation=orientation):
                with Image.open(BytesIO(normalize_image_bytes(jpeg_with_orientation(orientation)))) as result:
                    self.assertEqual(result.format, 'PNG')
                    self.assertEqual(result.size, (20, 40))

    def test_upright_photo_keeps_its_size(self):
        with Image.open(BytesIO(normalize_image_bytes(jpeg_with_orientation(1)))) as result:
            self.assertEqual(result.size, (40, 20))


if __name__ == '__main__':
    unittest.main()
