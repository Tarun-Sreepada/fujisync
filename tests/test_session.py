"""Against the fake camera: connect, thumbnail sync, download, live view, shooting."""
from fujisync.camera import FujiCamera, catalog, transfer


def connect(live=False):
    cam = FujiCamera("127.0.0.1")
    cam.connect(live=live)
    return cam


def test_connect_reads_name_and_count(camera):
    cam = connect()
    try:
        assert cam.cam_name == "X-T30 II"
        assert cam.num_objects == 2
    finally:
        cam.close()


def test_gallery_connect_never_sets_df22_in_remote_mode(camera):
    cam = connect()
    cam.close()
    assert not any(op == 0x1016 and p[0] == 0xDF22 for op, p in camera.ops)


def test_thumbnail_sync_writes_cache(camera, isolated):
    cam = connect()
    try:
        photos = transfer.sync_thumbnails(cam)
    finally:
        cam.close()
    assert [p.name for p in photos] == ["DSCF0002.JPG", "DSCF0001.JPG"]
    assert all(p.thumb_path.read_bytes().startswith(b"\xff\xd8") for p in photos)
    assert len(catalog.load().photos) == 2


def test_download_selected_is_byte_identical(camera, isolated):
    dest = isolated["PHOTO_DIR"]
    cam = connect()
    try:
        done = transfer.download(cam, dest, keys=["DSCF0001.JPG|20261030T120000"])
    finally:
        cam.close()
    assert [i.name for i in done] == ["DSCF0001.JPG"]
    assert (dest / "DSCF0001.JPG").read_bytes() == camera.photos[1].data
    assert not (dest / "DSCF0002.JPG").exists()
    assert not list(dest.glob("*.part"))


def test_live_view_frames_and_shoot(camera):
    cam = connect(live=True)
    try:
        assert cam.live
        n, jpg = cam.stream.wait_frame(0, timeout=5)
        assert jpg.startswith(b"\xff\xd8") and jpg.endswith(b"\xff\xd9")
        assert cam.stream.wait_frame(n, timeout=5)[0] > n
        cam.shoot()
        assert camera.captures == 1
    finally:
        cam.close()
    assert not cam.live
