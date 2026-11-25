#!/usr/bin/env python3
"""Read D2R game data tables from the local client.

The Steam build of D2R (build 93236+) uses a self-contained "static container"
layout: ``data/.build.config`` plus flat ``NN-NNNNNNNN.data`` files.  File
locations are encoded in their 16-byte encoding keys and the directory tree is
stored as a TVFS manifest inside a zlib/BLTE blob.  This module reads that
format directly, so only the requested files are decoded instead of extracting
the whole ~45 GB game.

Only read-only operations are performed.  The extracted tables are written to
``tools/base-data/`` (git-ignored) by the CLI script.
"""

from __future__ import annotations

import os
import zlib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_TABLES = ("weapons.txt", "armor.txt", "itemtypes.txt")


class D2RDataError(RuntimeError):
    """Raised when the D2R data storage cannot be read."""


@dataclass(frozen=True)
class KeyLayout:
    chunk_bits: int
    archive_bits: int
    offset_bits: int
    flags: int


@dataclass(frozen=True)
class SteamBuildConfig:
    root_ckey: bytes
    vfs_root_ekey: bytes
    vfs_subdir_ekeys: tuple[bytes, ...]
    key_layout_index_bits: int
    key_layouts: dict[int, KeyLayout]

    @classmethod
    def load(cls, path: Path) -> "SteamBuildConfig":
        values: dict[str, list[str]] = {}
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().split()

        def hex_token(tokens: list[str], pos: int, name: str) -> bytes:
            try:
                data = bytes.fromhex(tokens[pos])
            except (IndexError, ValueError) as exc:
                raise D2RDataError(f".build.config: invalid {name}") from exc
            if len(data) != 16:
                raise D2RDataError(
                    f".build.config: {name} is {len(data)} bytes, expected 16"
                )
            return data

        if "vfs-root" not in values:
            raise D2RDataError(
                ".build.config is missing 'vfs-root'; not a Steam static-container install"
            )

        root = b""
        if "root" in values and values["root"]:
            try:
                root = bytes.fromhex(values["root"][0])
            except ValueError:
                root = b""

        vfs_root = values["vfs-root"]
        vfs_root_ekey = hex_token(vfs_root, 1 if len(vfs_root) > 1 else 0, "vfs-root")

        subdirs: list[bytes] = []
        for key, tokens in values.items():
            if not key.startswith("vfs-") or key == "vfs-root":
                continue
            suffix = key[4:]
            if suffix.isdigit() and tokens:
                subdirs.append(hex_token(tokens, 1 if len(tokens) > 1 else 0, key))

        index_bits = int(values.get("key-layout-index-bits", ["0"])[0])
        layouts: dict[int, KeyLayout] = {}
        for key, tokens in values.items():
            prefix = "key-layout-"
            if not key.startswith(prefix) or not key[len(prefix):].isdigit():
                continue
            if len(tokens) < 3:
                raise D2RDataError(f".build.config: invalid {key}")
            layouts[int(key[len(prefix):])] = KeyLayout(
                chunk_bits=int(tokens[0]),
                archive_bits=int(tokens[1]),
                offset_bits=int(tokens[2]),
                flags=int(tokens[3]) if len(tokens) > 3 else 0,
            )
        if not layouts:
            raise D2RDataError(".build.config has no key-layout entries")

        return cls(
            root_ckey=root,
            vfs_root_ekey=vfs_root_ekey,
            vfs_subdir_ekeys=tuple(subdirs),
            key_layout_index_bits=index_bits,
            key_layouts=layouts,
        )


class StaticContainer:
    """Reader for the flat Steam static-container data files."""

    def __init__(self, data_dir: Path, config: SteamBuildConfig) -> None:
        self.data_dir = data_dir
        self.config = config
        slots = 1 << config.key_layout_index_bits
        self.layouts: list[KeyLayout | None] = [None] * slots
        for index, layout in config.key_layouts.items():
            if index >= slots:
                raise D2RDataError(
                    f"key-layout-{index} is outside index-bits {config.key_layout_index_bits}"
                )
            self.layouts[index] = layout

    @staticmethod
    def _extract_bits(value: int, start: int, count: int) -> int:
        if count == 0:
            return 0
        return (value >> start) & ((1 << count) - 1)

    def location(self, ekey: bytes) -> tuple[int, int, int]:
        if len(ekey) < 16:
            raise D2RDataError("encoding key is shorter than 16 bytes")
        high = int.from_bytes(ekey[8:16], "big")
        index_offset = 56 - self.config.key_layout_index_bits
        layout_index = self._extract_bits(high, index_offset, self.config.key_layout_index_bits)
        if layout_index >= len(self.layouts) or self.layouts[layout_index] is None:
            raise D2RDataError(f"no key-layout for index {layout_index}")
        layout = self.layouts[layout_index]

        chunk_offset = index_offset - layout.chunk_bits
        chunk = self._extract_bits(high, chunk_offset, layout.chunk_bits)
        archive_offset = chunk_offset - layout.archive_bits
        archive = self._extract_bits(high, archive_offset, layout.archive_bits)
        offset_offset = archive_offset - layout.offset_bits
        raw_offset = self._extract_bits(high, offset_offset, layout.offset_bits)
        byte_offset = raw_offset if layout.flags == 0 else raw_offset * layout.flags
        return chunk, archive, byte_offset

    def data_path(self, ekey: bytes) -> Path:
        chunk, archive, _ = self.location(ekey)
        return self.data_dir / f"{chunk:02d}-{archive:08x}.data"

    def read_ekey(self, ekey: bytes) -> bytes:
        path = self.data_path(ekey)
        _, _, offset = self.location(ekey)
        try:
            with path.open("rb") as handle:
                handle.seek(offset)
                head = handle.read(8)
                if len(head) != 8:
                    raise D2RDataError(f"short read at {path}:{offset}")

                if head[:2] == b"BL":
                    header_size = int.from_bytes(head[4:8], "big")
                    handle.seek(offset)
                    header = handle.read(header_size)
                    if len(header) != header_size:
                        raise D2RDataError(f"short BLTE header at {path}:{offset}")
                    if header_size == 0:
                        total = 9
                    else:
                        if header[8] != 0x0F:
                            raise D2RDataError(
                                f"unsupported BLTE frame flag 0x{header[8]:02x} at {path}:{offset}"
                            )
                        block_count = int.from_bytes(header[9:12], "big")
                        total = header_size
                        pos = 12
                        for _ in range(block_count):
                            total += int.from_bytes(header[pos:pos + 4], "big")
                            pos += 24
                    handle.seek(offset)
                    blob = handle.read(total)
                    if len(blob) != total:
                        raise D2RDataError(f"short BLTE blob at {path}:{offset}")
                    return _decode_blte(blob)

                if head[0] == 0x78:
                    # Raw zlib stream (used by the TVFS VFS root).
                    handle.seek(offset)
                    decompressor = zlib.decompressobj()
                    out = bytearray()
                    while not decompressor.eof:
                        chunk = handle.read(64 * 1024)
                        if not chunk:
                            break
                        out.extend(decompressor.decompress(chunk))
                    if not decompressor.eof:
                        raise D2RDataError(f"truncated zlib blob at {path}:{offset}")
                    return bytes(out)

                raise D2RDataError(
                    f"unsupported blob header {head[:2].hex()} at {path}:{offset}"
                )
        except FileNotFoundError as exc:
            raise D2RDataError(f"data file not found: {path}") from exc


def _decode_blte(data: bytes) -> bytes:
    if len(data) < 8 or data[:4] != b"BLTE":
        raise D2RDataError("not a BLTE blob")
    header_size = int.from_bytes(data[4:8], "big")
    if header_size == 0:
        mode = data[8]
        payload = data[9:]
        if mode == 0x4E:
            return payload
        if mode == 0x5A:
            return zlib.decompress(payload)
        raise D2RDataError(f"unsupported BLTE block mode 0x{mode:02x}")

    if len(data) < 12 or data[8] != 0x0F:
        raise D2RDataError("unsupported BLTE header")
    block_count = int.from_bytes(data[9:12], "big")
    blocks: list[tuple[int, int]] = []
    pos = 12
    for _ in range(block_count):
        compressed = int.from_bytes(data[pos:pos + 4], "big")
        decompressed = int.from_bytes(data[pos + 4:pos + 8], "big")
        blocks.append((compressed, decompressed))
        pos += 24

    out = bytearray()
    pos = header_size
    for index, (compressed, _decompressed) in enumerate(blocks):
        end = pos + compressed
        if end > len(data):
            raise D2RDataError(f"BLTE block {index} extends past the blob")
        mode = data[pos]
        payload = data[pos + 1:end]
        if mode == 0x4E:
            out.extend(payload)
        elif mode == 0x5A:
            out.extend(zlib.decompress(payload))
        elif mode == 0x45:
            raise D2RDataError(f"BLTE block {index} is encrypted")
        else:
            raise D2RDataError(f"unsupported BLTE block mode 0x{mode:02x}")
        pos = end
    return bytes(out)


def _offset_field_size(table_size: int) -> int:
    if table_size <= 0xFF:
        return 1
    if table_size <= 0xFFFF:
        return 2
    if table_size <= 0xFFFFFF:
        return 3
    return 4


def _read_u32be(data: bytes, offset: int) -> int:
    return int.from_bytes(data[offset:offset + 4], "big")


def _walk_tvfs(
    data: bytes,
    container: StaticContainer,
    subdirs: dict[bytes, bytes],
    prefix: bytes = b"",
    depth: int = 0,
) -> list[tuple[str, list[tuple[int, int, bytes]]]]:
    if data[:4] != b"TVFS":
        raise D2RDataError("not a TVFS manifest")
    if len(data) < 36:
        raise D2RDataError("TVFS header is truncated")

    ekey_size = data[6]
    path_offset = _read_u32be(data, 12)
    path_size = _read_u32be(data, 16)
    vfs_offset = _read_u32be(data, 20)
    vfs_size = _read_u32be(data, 24)
    cft_offset = _read_u32be(data, 28)
    cft_size = _read_u32be(data, 32)
    cft_offs_size = _offset_field_size(cft_size)

    path_table = data[path_offset:path_offset + path_size]
    vfs_table = data[vfs_offset:vfs_offset + vfs_size]
    cft_table = data[cft_offset:cft_offset + cft_size]
    if path_table[:1] == b"\xff":
        path_table = path_table[5:]

    def read_span(pos: int) -> tuple[tuple[int, int, bytes], int]:
        if pos + 8 + cft_offs_size > len(vfs_table):
            raise D2RDataError("TVFS span is truncated")
        content_offset = _read_u32be(vfs_table, pos)
        content_size = _read_u32be(vfs_table, pos + 4)
        cft_pos = int.from_bytes(
            vfs_table[pos + 8:pos + 8 + cft_offs_size], "big"
        )
        if cft_pos + ekey_size > len(cft_table):
            raise D2RDataError("TVFS CFT offset is out of bounds")
        ekey = cft_table[cft_pos:cft_pos + ekey_size]
        return (content_offset, content_size, ekey), pos + 8 + cft_offs_size

    files: list[tuple[str, list[tuple[int, int, bytes]]]] = []

    def walk(table: bytes, path: bytes) -> None:
        pos = 0
        while pos < len(table):
            flags = 0
            if table[pos] == 0:
                flags |= 1
                pos += 1

            name = b""
            if pos < len(table) and table[pos] != 0xFF:
                length = table[pos]
                pos += 1
                name = table[pos:pos + length]
                pos += length

            if pos < len(table) and table[pos] == 0:
                flags |= 2
                pos += 1

            node = None
            if pos < len(table):
                if table[pos] == 0xFF:
                    node = _read_u32be(table, pos + 1)
                    flags |= 4
                    pos += 5
                else:
                    flags |= 2

            current = path
            if flags & 1:
                current += b"/"
            current += name
            if flags & 2:
                current += b"/"

            if not (flags & 4):
                continue
            if node & 0x80000000:
                folder_size = (node & 0x7FFFFFFF) - 4
                if folder_size < 0 or folder_size > len(table) - pos:
                    raise D2RDataError("TVFS folder exceeds the path table")
                walk(table[pos:pos + folder_size], current)
                pos += folder_size
                continue

            vfs_pos = node
            if vfs_pos >= len(vfs_table):
                continue
            span_count = vfs_table[vfs_pos]
            if span_count == 0 or span_count > 224:
                continue
            span_pos = vfs_pos + 1
            spans: list[tuple[int, int, bytes]] = []
            for _ in range(span_count):
                span, span_pos = read_span(span_pos)
                spans.append(span)

            if len(spans) == 1 and spans[0][2][:9] in subdirs and depth < 16:
                sub_data = container.read_ekey(subdirs[spans[0][2][:9]])
                sub_prefix = current.rstrip(b"/") + b"/"
                files.extend(
                    _walk_tvfs(sub_data, container, subdirs, sub_prefix, depth + 1)
                )
            else:
                clean = current.strip(b"/").decode("utf-8", "replace")
                clean = clean.replace("//", "/")
                files.append((clean, spans))

    walk(path_table, prefix)
    return files


def find_game_dir(explicit: str | Path | None = None) -> Path | None:
    """Find a D2R install containing a Steam static-container build config."""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit).expanduser())
    env = os.environ.get("D2R_GAME_DIR")
    if env:
        candidates.append(Path(env).expanduser())

    here = Path(__file__).resolve()
    # .../mods/Will/tools/d2r_casc.py -> .../<D2R install>
    if len(here.parents) > 3:
        candidates.append(here.parents[3])
    for parent in Path.cwd().resolve().parents:
        candidates.append(parent)

    candidates.append(
        Path.home()
        / ".local/share/Steam/steamapps/common/Diablo II Resurrected"
    )

    seen: set[Path] = set()
    for candidate in candidates:
        try:
            candidate = candidate.resolve()
        except OSError:
            continue
        if candidate in seen:
            continue
        seen.add(candidate)
        for data_name in ("data", "Data"):
            if (candidate / data_name / ".build.config").is_file():
                return candidate
    return None


def extract_tables(
    game_dir: str | Path,
    tables: tuple[str, ...] = DEFAULT_TABLES,
    output_dir: str | Path | None = None,
) -> dict[str, bytes]:
    """Extract the requested ``global/excel/*.txt`` tables from a Steam install."""
    game_dir = Path(game_dir).expanduser()
    data_dir = game_dir / "data"
    if not (data_dir / ".build.config").is_file():
        data_dir = game_dir / "Data"
    build_config = data_dir / ".build.config"
    if not build_config.is_file():
        raise D2RDataError(
            f"no .build.config found under {game_dir}; "
            "only the Steam static-container layout is supported"
        )

    config = SteamBuildConfig.load(build_config)
    container = StaticContainer(data_dir, config)
    subdirs = {ekey[:9]: ekey for ekey in config.vfs_subdir_ekeys}
    root = container.read_ekey(config.vfs_root_ekey)
    files = _walk_tvfs(root, container, subdirs)

    wanted = set(tables)
    matches: dict[str, list[tuple[int, int, bytes]]] = {}
    for path, spans in files:
        for name in wanted:
            if path.endswith(f"global/excel/{name}"):
                matches[name] = spans
                break
    missing = wanted - matches.keys()
    if missing:
        raise D2RDataError(
            "could not find in the client: " + ", ".join(sorted(missing))
        )

    result: dict[str, bytes] = {}
    for name in tables:
        content = bytearray()
        for content_offset, content_size, ekey in matches[name]:
            blob = container.read_ekey(ekey)
            if content_size:
                content.extend(blob[content_offset:content_offset + content_size])
            else:
                content.extend(blob)
        result[name] = bytes(content)

    if output_dir is not None:
        output = Path(output_dir)
        output.mkdir(parents=True, exist_ok=True)
        for name, data in result.items():
            (output / name).write_bytes(data)
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-dir", help="D2R install directory")
    parser.add_argument(
        "-o",
        "--output",
        default="tools/base-data",
        help="output directory (default: tools/base-data)",
    )
    args = parser.parse_args()
    game = find_game_dir(args.game_dir)
    if game is None:
        raise SystemExit("D2R install not found; pass --game-dir")
    print(f"Reading {game} ...")
    tables = extract_tables(game, output_dir=args.output)
    for name, data in tables.items():
        print(f"{name}: {len(data)} bytes")
