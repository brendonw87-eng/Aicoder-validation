FROM rust:1.100.1-bookworm
RUN rustup component add rustfmt clippy && apt-get update && apt-get install -y --no-install-recommends nodejs cmake clang pkg-config && rm -rf /var/lib/apt/lists/*
ENV RUSTUP_HOME=/usr/local/rustup CARGO_HOME=/cargo HOME=/tmp
WORKDIR /source
