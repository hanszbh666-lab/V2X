// Derived from d:/V2X/sumo/net.xml
// convBoundary="0.00,0.00,200.00,200.00"; junction center at (100,100)

export const SUMO_BOUNDARY = {
  minX: 0,
  minY: 0,
  maxX: 200,
  maxY: 200,
}

// Road band taken from lane centerlines in net.xml:
// Horizontal (west<->east): y in [89.4, 110.6]
// Vertical   (south<->north): x in [89.4, 110.6]
export const ROAD_BAND = {
  min: 89.4,
  max: 110.6,
}

// Junction shape in net.xml roughly spans [86.4, 113.6] in both axes
export const JUNCTION_BOX = {
  min: 86.4,
  max: 113.6,
}

// Lane centerlines (meters in SUMO world coordinates)
// 三车道配置
export const LANE_CENTERS = {
  // incoming to center (从外向中心，3条车道)
  n2c_x: [90.8, 95.2, 99.6],       // 北向南入口：3车道
  s2c_x: [109.2, 104.8, 100.4],    // 南向北入口：3车道
  w2c_y: [90.8, 95.2, 99.6],       // 西向东入口：3车道
  e2c_y: [109.2, 104.8, 100.4],    // 东向西入口：3车道

  // outgoing from center (从中心向外，3条车道)
  c2n_x: [109.2, 104.8, 100.4],    // 向北出口：3车道
  c2s_x: [90.8, 95.2, 99.6],       // 向南出口：3车道
  c2w_y: [109.2, 104.8, 100.4],    // 向西出口：3车道
  c2e_y: [90.8, 95.2, 99.6],       // 向东出口：3车道
}

export const CROSSWALK = {
  // Crossing lanes show width ~4 and span ~19.2 around the junction.
  // We render zebra stripes in four directions based on these bounds.
  min: 88.4,
  max: 111.6,
  bandWidth: 4.0,
}
