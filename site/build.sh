# The demo is this folder plus three files that it shares with the live page.
set -eu
rm -rf out/site
mkdir -p out/site
cp site/index.html site/demo.css site/demo.js site/paper.json out/site/
cp openbook/web/style.css openbook/web/parts.js openbook/web/icon.svg out/site/
