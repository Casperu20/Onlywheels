import { BufferGeometry, Matrix4, Vector3 } from "three";

import type { WheelAnchors } from "./carGeometry";

interface ComponentBounds {
  min: [number, number, number];
  max: [number, number, number];
}

/**
 * Removes disconnected GLB geometry pieces clustered around the configured wheel anchors.
 * Some car assets merge their unnamed tyres and rims into larger meshes.
 */
export function removeWheelComponents(
  geometry: BufferGeometry,
  matrixWorld: Matrix4,
  anchors: WheelAnchors,
  sourceLength: number,
): BufferGeometry | null {
  const position = geometry.getAttribute("position");
  const index = geometry.getIndex();
  if (!position || !index || index.count < 3 || index.count % 3 !== 0 || !Number.isFinite(sourceLength) || sourceLength <= 0) {
    return null;
  }

  const parents = new Int32Array(position.count);
  for (let vertex = 0; vertex < parents.length; vertex += 1) parents[vertex] = vertex;

  const find = (value: number): number => {
    let root = value;
    while (parents[root] !== root) root = parents[root];
    while (parents[value] !== value) {
      const next = parents[value];
      parents[value] = root;
      value = next;
    }
    return root;
  };
  const join = (left: number, right: number) => {
    const leftRoot = find(left);
    const rightRoot = find(right);
    if (leftRoot !== rightRoot) parents[rightRoot] = leftRoot;
  };

  for (let triangle = 0; triangle < index.count; triangle += 3) {
    const first = index.getX(triangle);
    join(first, index.getX(triangle + 1));
    join(first, index.getX(triangle + 2));
  }

  const worldPositions = new Float64Array(position.count * 3);
  const point = new Vector3();
  for (let vertex = 0; vertex < position.count; vertex += 1) {
    point.fromBufferAttribute(position, vertex).applyMatrix4(matrixWorld);
    const offset = vertex * 3;
    worldPositions[offset] = point.x;
    worldPositions[offset + 1] = point.y;
    worldPositions[offset + 2] = point.z;
  }

  const components = new Map<number, ComponentBounds>();
  for (let triangle = 0; triangle < index.count; triangle += 3) {
    const vertices = [index.getX(triangle), index.getX(triangle + 1), index.getX(triangle + 2)];
    const root = find(vertices[0]);
    let bounds = components.get(root);
    if (!bounds) {
      bounds = {
        min: [Number.POSITIVE_INFINITY, Number.POSITIVE_INFINITY, Number.POSITIVE_INFINITY],
        max: [Number.NEGATIVE_INFINITY, Number.NEGATIVE_INFINITY, Number.NEGATIVE_INFINITY],
      };
      components.set(root, bounds);
    }
    for (const vertex of vertices) {
      for (let axis = 0; axis < 3; axis += 1) {
        const value = worldPositions[vertex * 3 + axis];
        bounds.min[axis] = Math.min(bounds.min[axis], value);
        bounds.max[axis] = Math.max(bounds.max[axis], value);
      }
    }
  }

  const lengthAxis = anchors.axis === "x" ? 0 : 2;
  const sideAxis = lengthAxis === 0 ? 2 : 0;
  const nearWheel = sourceLength * 0.055;
  const nearAxle = sourceLength * 0.07;
  const maxWheelSpan = sourceLength * 0.35;
  const maxAxleSpan = sourceLength * 0.16;
  const wheelComponents = new Set<number>();

  for (const [root, bounds] of components) {
    const center = bounds.min.map((minimum, axis) => (minimum + bounds.max[axis]) / 2);
    const planeSpan = Math.max(bounds.max[lengthAxis] - bounds.min[lengthAxis], bounds.max[1] - bounds.min[1]);
    const axleSpan = bounds.max[sideAxis] - bounds.min[sideAxis];
    if (planeSpan > maxWheelSpan || axleSpan > maxAxleSpan) continue;

    if (
      anchors.wheels.some(
        (wheel) =>
          Math.hypot(center[lengthAxis] - wheel[anchors.axis], center[1] - wheel.y) <= nearWheel &&
          Math.abs(center[sideAxis] - wheel[sideAxis === 0 ? "x" : "z"]) <= nearAxle,
      )
    ) {
      wheelComponents.add(root);
    }
  }

  if (!wheelComponents.size) return null;

  const groups = geometry.groups;
  const keptByGroup = (groups.length ? groups : [{ start: 0, count: index.count, materialIndex: 0 }]).map(
    () => [] as number[],
  );
  for (let triangle = 0; triangle < index.count; triangle += 3) {
    if (wheelComponents.has(find(index.getX(triangle)))) continue;
    const groupIndex = groups.findIndex(
      (group) => triangle >= group.start && triangle + 2 < group.start + group.count,
    );
    const bucket = keptByGroup[Math.max(groupIndex, 0)];
    bucket.push(index.getX(triangle), index.getX(triangle + 1), index.getX(triangle + 2));
  }

  const filtered = geometry.clone();
  const filteredIndices: number[] = [];
  for (const indices of keptByGroup) filteredIndices.push(...indices);
  filtered.setIndex(filteredIndices);
  filtered.clearGroups();
  if (groups.length) {
    let start = 0;
    groups.forEach((group, groupIndex) => {
      const count = keptByGroup[groupIndex].length;
      if (count) filtered.addGroup(start, count, group.materialIndex);
      start += count;
    });
  }
  return filtered;
}
