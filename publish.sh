#!/usr/bin/env bash
# Replaces the gh-pages branch with the current www/ (one commit, so old weights do not pile up).
set -e
cd "$(dirname "$0")/www"
rm -rf .git
git init -q -b gh-pages
git -c core.autocrlf=false add -A
git -c core.autocrlf=false -c user.name="$(git -C .. config user.name)" -c user.email="$(git -C .. config user.email)" commit -qm "Publish build"
git push -qf "$(git -C .. remote get-url origin)" gh-pages
rm -rf .git
