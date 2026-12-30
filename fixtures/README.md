# Agni Studio Deterministic Fixture Catalog (`seed = 1729`)

Fixtures are generated programmatically by `packages/bench_harness/src/fixtures.agni` (`GENERATOR_VERSION = "1.0.0"`, `DEFAULT_SEED = 1729`, PRNG: `SplitMix64`) with real SHA-256 file and tree digests (`std::crypto::sha2::Sha256`).

Do NOT commit generated multi-megabyte `XL/` binaries or real consumer repository files (`R`) here.

| Suite | Contents | Verification Rule |
|---|---|---|
| `S/` | 200-line valid `.agni`, diagnostic variant, empty project, no-compiler & first-run state | Byte-identical SHA-256 across clean temp dirs; `S/valid.agni` checked with `agni 0.18.0` |
| `M/` | 100,000 source lines across 500 valid `.agni` files in 10 packages + 20-open-doc manifest | Exact line count `100000`, `511` files (`500` `.agni` + `10` `agni.toml` + manifest), max file `<= 1 MiB` |
| `L/` | Metadata/staged manifest modeling 1M lines / 5,000 files / 10k burst + shard/ignored/target files | Deterministic SHA-256 tree digest |
| `T/` | 100,000-line 1–3 MiB source fixture + 10,000 dispersed + 10,000 localized edit trace + oracle | Exact initial lines `100000`, deterministic `oracle_sha256` |
| `XL/` | `10 MiB` source, `1 MiB` single line, `4 MiB - 1`, `4 MiB`, `4 MiB + 1`, CRLF, malformed UTF-8, binary, 100 MiB log metadata | Exact byte sizes (`10485760`, `1048576`, `4194303`, `4194304`, `4194305`) |
| `U/` | `a😀b\r\nnext`, tabs + combining accent, ZWJ emoji (no LF), CJK, RTL/mixed, ligatures (no LF) + `oracle.json` | Exact byte/UTF-16/scalar/grapheme oracles (before `b`: byte 5, UTF-16 3, grapheme 2; next line byte 8) |
| `F/` | 10 deterministic fault scenarios (`interrupted_save`, `renamed_dir`, `permission_loss`, `full_disk_sim`, `lost_gpu`, `stopped_child`, `delayed_reply`, `missing_sdk`, `duplicate_completion`, `corrupt_session.bin`) | Exact count `10`, deterministic SHA-256 |
| `R/` | Read-only pinned consumer inputs (`kiln`, `pageweir`, `vortex-game`) | Recorded in `bench/baseline_manifest.json` without mutation |
