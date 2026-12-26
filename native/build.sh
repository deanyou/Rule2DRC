#!/bin/sh
set -eu
root=$(cd "$1" && pwd)
dest=${2:-./rect-check}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/src"
cp "$(dirname "$0")/rect_check.rs" "$work/src/main.rs"
cp "$root/Cargo.lock" "$work/Cargo.lock"
cat > "$work/Cargo.toml" <<EOF
[package]
name = "rect-check"
version = "0.1.0"
edition = "2021"
[dependencies]
floorplan-core = { path = "$root/crates/floorplan-core" }
EOF
cargo build --manifest-path "$root/Cargo.toml" --locked --release --lib
cargo build --manifest-path "$work/Cargo.toml" --offline --release --target-dir "$work/target"
cp "$work/target/release/rect-check" "$dest"
