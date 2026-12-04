#!/usr/bin/env bash
set -euo pipefail

PKG_NAME="enigma2-plugin-extensions-simpleyoutube"
VERSION="${1:-1.0.0}"
ARCH="${2:-all}" # default architecture is "all" for Python plugins

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_SRC="${ROOT_DIR}/plugin/Extensions/SimpleYouTube"
BUILD_DIR="${ROOT_DIR}/build_ipk"
DIST_DIR="${ROOT_DIR}/dist"

if [ ! -f "${PLUGIN_SRC}/plugin.py" ]; then
    echo "Error: File not found: ${PLUGIN_SRC}/plugin.py"
    exit 1
fi

rm -rf "${BUILD_DIR}"
mkdir -p "${BUILD_DIR}/CONTROL"
mkdir -p "${BUILD_DIR}/data/usr/lib/enigma2/python/Plugins/Extensions/SimpleYouTube"
mkdir -p "${DIST_DIR}"

# copy plugin files to the build directory
cp "${PLUGIN_SRC}/__init__.py" "${BUILD_DIR}/data/usr/lib/enigma2/python/Plugins/Extensions/SimpleYouTube/"
cp "${PLUGIN_SRC}/plugin.py" "${BUILD_DIR}/data/usr/lib/enigma2/python/Plugins/Extensions/SimpleYouTube/"

if [ -f "${PLUGIN_SRC}/plugin.png" ]; then
    cp "${PLUGIN_SRC}/plugin.png" "${BUILD_DIR}/data/usr/lib/enigma2/python/Plugins/Extensions/SimpleYouTube/"
fi

if [ -d "${PLUGIN_SRC}/icons" ]; then
    cp -r "${PLUGIN_SRC}/icons" "${BUILD_DIR}/data/usr/lib/enigma2/python/Plugins/Extensions/SimpleYouTube/"
fi

# Remove possible .pyc/.pyo from the build (Enigma2 will compile them itself for its Python 2.7 version)
find "${BUILD_DIR}/data" -type f \( -name "*.pyc" -o -name "*.pyo" \) -delete
find "${BUILD_DIR}/data" -type d -name "__pycache__" -exec rm -rf {} +

# Create the control file for the package
cat << EOF > "${BUILD_DIR}/CONTROL/control"
Package: ${PKG_NAME}
Version: ${VERSION}
Description: Simple YouTube client for OpenPLi 5 SH4 (via external bridge)
Section: extra
Priority: optional
Maintainer: igor20192
Architecture: ${ARCH}
Homepage: https://github.com/igor20192/enigma2-simple-youtube-sh4
Depends: enigma2
EOF

# Script after installation
cat << 'EOF' > "${BUILD_DIR}/CONTROL/postinst"
#!/bin/sh
echo "SimpleYouTube installed. Please restart Enigma2 GUI to load the plugin."
exit 0
EOF
chmod 755 "${BUILD_DIR}/CONTROL/postinst"

# Script after removal
cat << 'EOF' > "${BUILD_DIR}/CONTROL/postrm"
#!/bin/sh
rm -rf /usr/lib/enigma2/python/Plugins/Extensions/SimpleYouTube
exit 0
EOF
chmod 755 "${BUILD_DIR}/CONTROL/postrm"

# Create the debian-binary file (required for .ipk format)
echo "2.0" > "${BUILD_DIR}/debian-binary"

tar --owner=0 --group=0 -czf "${BUILD_DIR}/control.tar.gz" -C "${BUILD_DIR}/CONTROL" .
tar --owner=0 --group=0 -czf "${BUILD_DIR}/data.tar.gz" -C "${BUILD_DIR}/data" .

IPK_FILE="${DIST_DIR}/${PKG_NAME}_${VERSION}_${ARCH}.ipk"
rm -f "${IPK_FILE}"

# Create the .ipk package using ar
(
    cd "${BUILD_DIR}"
    ar -r "${IPK_FILE}" debian-binary control.tar.gz data.tar.gz >/dev/null 2>&1
)

rm -rf "${BUILD_DIR}"
echo "Done: ${IPK_FILE}"