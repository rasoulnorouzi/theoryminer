# The JavaScript of the map page

This folder builds `theoryminer/data/sigma-bundle.min.js`. The map page of `draw_map()` uses it.
Users do not need this folder or Node.js. The wheel holds the built file.

The bundle holds sigma.js (WebGL drawing), graphology (the graph) and ForceAtlas2 (the layout).
All have the MIT licence. `package.json` pins the exact versions.

To build the bundle again, for example after a version change:

1. Install Node.js 18 or newer.
2. Run `npm ci` in this folder.
3. Run `npm run build` in this folder.

The build also writes `theoryminer/data/sigma-bundle-LICENSES.md`.
It stops with an error if a package does not have the MIT licence.
