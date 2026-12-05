import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest import mock

SPEC = importlib.util.spec_from_file_location("persistence_fixture", Path(__file__).with_name("persistence_fixture.py"))
FIXTURE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(FIXTURE)


class PersistenceFixtureTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.home = Path(self.temporary.name)
        with mock.patch.object(FIXTURE.subprocess, "run"):
            FIXTURE.seed(self.home, "split")
        runtime = self.home / ".steam"
        (runtime / "steam.sh").touch()
        helper = runtime / "steamrt64/steamwebhelper"
        helper.parent.mkdir()
        helper.touch(mode=0o755)
        self.data = self.home / ".steam/steam"
        self.config = self.data / "config/config.vdf"
        self.manifest = self.data / "steamapps/appmanifest_3240220.acf"

    def test_valid_vdf_accepts_normalization_and_new_client_fields(self):
        self.config.write_text(FIXTURE.CONFIG.replace(
            '"AutoUpdateWindowEnd" "4"', '"AutoUpdateWindowEnd" "4"\n"HardwareSeen" "new"').replace("    ", "\t"))
        FIXTURE.verify(self.home, "split")
        self.assertEqual(FIXTURE.vdf('"a"{"b"{"c" "d"}}'), {"a": {"b": {"c": "d"}}})

    def test_old_literal_or_lost_meaningful_preference_is_red(self):
        with self.assertRaises(ValueError):
            FIXTURE.vdf("user-config")
        self.config.write_text(FIXTURE.CONFIG.replace('"AutoUpdateWindowEnabled" "1"', '"AutoUpdateWindowEnabled" "0"'))
        with self.assertRaisesRegex(AssertionError, "Lost Steam preference"):
            FIXTURE.verify(self.home, "split")

    def test_manifest_values_and_library_path_are_not_merely_nonempty(self):
        for key, old, new in (("appid", "3240220", "999"), ("installdir", "wolf-steam-fixture", "wrong"),
                              ("language", "english", "german")):
            with self.subTest(key=key):
                self.manifest.write_text(FIXTURE.MANIFEST.replace(f'"{key}" "{old}"', f'"{key}" "{new}"'))
                with self.assertRaisesRegex(AssertionError, "manifest"):
                    FIXTURE.verify(self.home, "split")
        self.manifest.write_text(FIXTURE.MANIFEST)
        (self.data / "steamapps/libraryfolders.vdf").write_text('"libraryfolders"{"0"{"path" "/wrong"}}')
        with self.assertRaisesRegex(AssertionError, "Lost library path"):
            FIXTURE.verify(self.home, "split")

    def test_changed_game_or_proton_data_or_replaced_inode_is_red(self):
        paths = ["steamapps/common/wolf-steam-fixture/data-sentinel.bin",
                 "steamapps/compatdata/3240220/pfx/drive_c/users/steamuser/Documents/proton-sentinel.txt"]
        for relative in paths:
            path = self.data / relative
            content = path.read_bytes()
            path.write_bytes(b"lost")
            with self.subTest(relative=relative), self.assertRaisesRegex(AssertionError, "Changed sentinel"):
                FIXTURE.verify(self.home, "split")
            path.write_bytes(content)
        path = self.data / "steamapps/compatdata/3240220/pfx/sentinel"
        path.rename(path.with_suffix(".old"))
        path.write_bytes(b"prefix-sentinel")
        with self.assertRaisesRegex(AssertionError, "Moved/replaced sentinel"):
            FIXTURE.verify(self.home, "split")

    def test_fresh_home_has_no_preseeded_steam_and_recreates_aliases(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            FIXTURE.seed(home, "fresh")
            self.assertFalse((home / ".steam").exists())
            runtime = home / ".local/share/Steam"
            runtime.mkdir(parents=True)
            (runtime / "steam.sh").touch()
            helper = runtime / "steamrt64/steamwebhelper"
            helper.parent.mkdir()
            helper.touch(mode=0o755)
            (home / ".steam").mkdir()
            for name in ("root", "steam"):
                (home / ".steam" / name).symlink_to(runtime)
            FIXTURE.verify(home, "fresh")
