#!/bin/bash
# Double-click this file on a Mac to start the app.
# The first start takes a few minutes, because it installs everything.

# If something goes wrong, show a message and keep the window open.
stop() {
    echo
    echo "$1"
    echo
    read -n 1 -s -r -p "Press any key to close."
    echo
    exit 1
}

# Go to the folder of this file.
cd "$(dirname "$0")" || stop "The project folder could not be opened."

# The environment must exist and work. It can stop working after a Python update.
if ! venv/bin/python -c "" 2>/dev/null; then
    # Look for Python 3.11 or newer.
    PYTHON=""
    for name in python3 python3.15 python3.14 python3.13 python3.12 python3.11; do
        if "$name" -c "import sys; sys.exit(sys.version_info < (3, 11))" 2>/dev/null; then
            PYTHON="$name"
            break
        fi
    done
    if [ -z "$PYTHON" ]; then
        stop "Python 3.11 or newer is missing. Please install it from https://www.python.org/downloads/ and try again."
    fi
    echo "Creating the Python environment..."
    "$PYTHON" -m venv --clear venv || stop "The Python environment could not be created."
fi

# Install the packages the first time, and again if requirements.txt has changed.
# After a successful installation we keep a copy of the list to compare with.
if ! cmp -s requirements.txt venv/installed.txt; then
    echo "Installing the packages. This can take a few minutes..."
    venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt \
        || stop "The packages could not be installed. Check your internet connection and try again."
    cp requirements.txt venv/installed.txt
fi

echo
echo "The app opens in your browser. To stop it, press Ctrl + C or close this window."
echo
venv/bin/python -m streamlit run app.py --server.showEmailPrompt false
