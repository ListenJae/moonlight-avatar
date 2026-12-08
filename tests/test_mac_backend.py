import unittest
from unittest.mock import patch, MagicMock
from capture.sources import enumerate_webcams
import cv2

class BackendTest(unittest.TestCase):
    def test_platform_backends(self):
        for platform, backend in [('darwin', cv2.CAP_AVFOUNDATION), ('win32', cv2.CAP_DSHOW), ('linux', cv2.CAP_ANY)]:
            camera = MagicMock()
            camera.isOpened.return_value = True
            camera.get.return_value = 30
            with patch('capture.sources.sys.platform', platform), patch('capture.sources.cv2.VideoCapture', return_value=camera) as create:
                self.assertEqual(len(enumerate_webcams(1)), 1)
                create.assert_called_once_with(0, backend)
                camera.release.assert_called_once()

if __name__ == '__main__': unittest.main()
