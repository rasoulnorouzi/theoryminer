# Licence

The code has the MIT licence. See the file
[`LICENSE`](https://github.com/rasoulnorouzi/theoryminer/blob/main/LICENSE).

These files keep their own licence:

| File | Licence |
|---|---|
| `theoryminer/data/ELSST_R5.rdf.gz` | ELSST, © CESSDA, CC BY-SA 4.0. See `theoryminer/data/ELSST_LICENSE.md`. |
| `sample_files/*.pdf` | open-access papers, CC BY 4.0. See `sample_files/SOURCES.md`. |
| `theoryminer/data/sigma-bundle.min.js` (sigma.js, graphology, ForceAtlas2) | MIT. See `theoryminer/data/sigma-bundle-LICENSES.md`. Each page that `draw_map()` writes holds a copy, with the licence text. |
| `theoryminer/data/cytoscape.min.js` and the fcose layout files (`layout-base.js`, `cose-base.js`, `cytoscape-fcose.js`) | MIT. Each page that `draw_map(engine="cytoscape")` writes holds a copy, with the licence text. |

## The papers that you download

`download_papers()` downloads open-access copies, and it obeys `robots.txt` by default. The
licence of each paper is in the `licence` column of its result. A licence such as CC BY permits
you to share the text; other licences do not. Check the licence before you publish the text of a
paper, for example in a notebook output.
