import freeze_part_holdout as build

build.OUT = build.ROOT / "runs/A_part_official_test_20261209_v5"
build.PREVIOUS = (
    *build.PREVIOUS,
    "runs/A_part_official_test_20261209_v1/manifest.json",
    "runs/A_part_official_test_20261209_v2/manifest.json",
    "runs/A_part_official_test_20261209_v3/manifest.json",
    "runs/A_part_official_test_20261209_v4/manifest.json",
)

if __name__ == "__main__":
    build.main()
