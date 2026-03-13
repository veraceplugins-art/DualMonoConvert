#!/bin/bash
# Build script — DualMonoConvert macOS
# Generates: dist/DualMonoConvert_v1.2_macOS.dmg
#
# Requirements:
#   pip install pyinstaller PyQt6 numpy soundfile pydub audioop-lts
#   brew install create-dmg

set -e

APP_NAME="DualMonoConvert"
VERSION="1.2"
DIST_DIR="dist"
DMG_NAME="${APP_NAME}_v${VERSION}_macOS.dmg"
APP_PATH="${DIST_DIR}/${APP_NAME}.app"

echo ""
echo "===================================================="
echo "  DualMonoConvert — macOS Build v${VERSION}"
echo "===================================================="

# ===== CHECK DEPENDENCIES =====
echo ""
echo "🔍 Checking dependencies..."

if ! command -v pyinstaller &> /dev/null; then
    echo "❌ pyinstaller not found. Run: pip install pyinstaller"
    exit 1
fi

if ! command -v create-dmg &> /dev/null; then
    echo "❌ create-dmg not found. Run: brew install create-dmg"
    exit 1
fi

echo "✅ All dependencies found"

# ===== CLEAN =====
echo ""
echo "🧹 Cleaning previous build..."
rm -rf build/ dist/ __pycache__/
echo "✅ Clean done"

# ===== BUILD .app =====
echo ""
echo "🔨 Building .app with PyInstaller..."
pyinstaller dualmonoconvert.spec --noconfirm

if [ ! -d "${APP_PATH}" ]; then
    echo "❌ Build failed: ${APP_PATH} not found"
    exit 1
fi

echo "✅ .app built successfully: ${APP_PATH}"

# ===== BUILD .dmg =====
echo ""
echo "💿 Building .dmg with create-dmg..."

# Remove previous dmg if exists
rm -f "${DIST_DIR}/${DMG_NAME}"

create-dmg \
    --volname "${APP_NAME} ${VERSION}" \
    --volicon "/System/Library/CoreServices/CoreTypes.bundle/Contents/Resources/GenericApplicationIcon.icns" \
    --window-pos 200 120 \
    --window-size 600 400 \
    --icon-size 100 \
    --icon "${APP_NAME}.app" 175 190 \
    --hide-extension "${APP_NAME}.app" \
    --app-drop-link 425 190 \
    --no-internet-enable \
    "${DIST_DIR}/${DMG_NAME}" \
    "${APP_PATH}"

echo ""
echo "===================================================="
echo "✅ Build complete!"
echo "   ${DIST_DIR}/${DMG_NAME}"
echo "===================================================="
echo ""
echo "⚠️  NOTA GATEKEEPER:"
echo "   Il .dmg non è firmato (no Apple Developer account)."
echo "   Chi lo riceve dovrà fare:"
echo "   tasto destro → Apri → Apri comunque"
echo "   oppure: System Settings → Privacy & Security → Open Anyway"
echo ""
