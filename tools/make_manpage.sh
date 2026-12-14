#!/bin/bash

PROJECT_AND_VERSION=$(python3 iiif_downloader.py --version)
PROJECT=${PROJECT_AND_VERSION:0:15}
VERSION=${PROJECT_AND_VERSION:16:5}

argparse-manpage --pyfile iiif_downloader.py \
--function set_parser \
--manual-title "General Commands Manual" \
--project-name "$PROJECT" \
--version "$VERSION" \
--description "The lightweight Python 3 downloader for IIIF documents" \
--url "https://github.com/ClaudioMartino/IIIF-Downloader" \
--author "Claudio Martino" \
--output docs/iiif_downloader.1
