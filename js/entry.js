// The parts of sigma.js, graphology and ForceAtlas2 that the map page uses.
// The bundle puts them on window.TM, so the page needs no module loader.
import Graph from "graphology";
import Sigma from "sigma";
import { pathLine, pathLoop, pathCurved, extremityArrow, layerDashed } from "sigma/rendering";
import forceAtlas2 from "graphology-layout-forceatlas2";
import FA2Layout from "graphology-layout-forceatlas2/worker";

window.TM = { Graph, Sigma, pathLine, pathLoop, pathCurved, extremityArrow, layerDashed, forceAtlas2, FA2Layout };
