/* OpenFreeMap / OpenMapTiles，底图数据来自 OpenStreetMap。 */
function addStreetMap(map, fallback) {
  if (!window.maplibregl || !document.createElement('canvas').getContext('webgl2') || !L.maplibreGL) throw new Error("WebGL unavailable");
  const source = "city";
  const name = ["coalesce", ["get", "name:zh-Hans"], ["get", "name:zh"], ["get", "name"], ""];
  const fill = (layer, color) => ({
    id: layer, source, "source-layer": layer, type: "fill", paint: {"fill-color": color}
  });
  const road = (id, color, width) => ({
    id, source, "source-layer": "transportation", type: "line",
    filter: ["==", ["geometry-type"], "LineString"],
    layout: {"line-join": "round", "line-cap": "round"},
    paint: {"line-color": color, "line-width": ["interpolate", ["exponential", 2], ["zoom"],
      11, 0.6, 20, ["*", width, ["match", ["get", "class"],
        ["motorway", "trunk", "primary"], 100, ["secondary", "tertiary"], 60,
        ["minor", "residential"], 35, 13]]]}
  });
  const label = (layer, minzoom, size, color, along = false) => ({
    id: layer + "-labels", source, "source-layer": layer, type: "symbol", minzoom,
    layout: {"text-field": name, "text-font": ["Noto Sans Regular"], "text-size": size,
      "symbol-placement": along ? "line" : "point", "text-padding": 5, "text-max-width": 9},
    paint: {"text-color": color, "text-halo-color": "#ffffff", "text-halo-width": 1.6}
  });
  const poi = label("poi", 16, 12, "#305975");
  poi.layout["text-offset"] = [0, 0.95];
  poi.layout["text-anchor"] = "top";
  const style = {
    version: 8,
    glyphs: "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
    sources: {city: {type: "vector", tiles: ["https://tiles.openfreemap.org/planet/latest/{z}/{x}/{y}.pbf"],
      minzoom: 0, maxzoom: 14}},
    layers: [
      {id: "ground", type: "background", paint: {"background-color": "#edf2f6"}},
      fill("landcover", "#d6e9cd"), fill("park", "#c0e4b6"), fill("water", "#a9d8f5"),
      road("border", "#c0cfdb", 1.09), road("street", "#ffffff", 1),
      {...fill("building", "#d5e1eb"), minzoom: 13, paint: {
        "fill-color": ["interpolate", ["linear"], ["zoom"], 14, "#dce6ee", 18, "#ceddeb"],
        "fill-outline-color": "#a9becf"}},
      {id: "poi-dots", source, "source-layer": "poi", type: "circle", minzoom: 17,
        paint: {"circle-radius": 4, "circle-stroke-width": 1.5, "circle-stroke-color": "#fff",
          "circle-color": ["match", ["get", "class"], "food", "#dc7837", "shop", "#9263be", "#4786ab"]}},
      poi, label("transportation_name", 12, 14, "#425565", true),
      label("place", 8, 15, "#274761")
    ]
  };
  const layer = L.maplibreGL({style, interactive: false, padding: 0.08,
    localIdeographFontFamily: "Microsoft YaHei, sans-serif"}).addTo(map);
  const gl = layer.getMaplibreMap();
  const loading = document.createElement("span");
  loading.className = "street-loading";
  loading.textContent = "正在绘制街道与房屋…";
  loading.setAttribute("role", "status");
  map.getContainer().appendChild(loading);
  const timer = setTimeout(() => {
    if (map.hasLayer(layer) && !gl.queryRenderedFeatures().length) fallback();
    loading.remove();
  }, 20000);
  function finish() {
    clearTimeout(timer);
    loading.remove();
  }
  gl.once("idle", () => {
    if (map.hasLayer(layer) && !gl.queryRenderedFeatures().length) fallback();
    finish();
  });
  layer.once("remove", finish);
  return layer;
}
