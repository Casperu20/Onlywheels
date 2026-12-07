import { BufferGeometry, Float32BufferAttribute, Matrix4 } from "three";
import { describe, expect, it } from "vitest";

import { removeWheelComponents } from "@/features/showroom3d/wheelGeometry";

const anchors = {
  axis: "x" as const,
  wheels: [
    { x: -1.2, y: 0.3, z: -0.7 },
    { x: -1.2, y: 0.3, z: 0.7 },
    { x: 1.2, y: 0.3, z: -0.7 },
    { x: 1.2, y: 0.3, z: 0.7 },
  ],
};

function makeGeometry() {
  const positions: number[] = [];
  const indices: number[] = [];
  for (const wheel of anchors.wheels) {
    positions.push(
      wheel.x - 0.04, wheel.y - 0.04, wheel.z,
      wheel.x + 0.04, wheel.y - 0.04, wheel.z,
      wheel.x, wheel.y + 0.04, wheel.z,
    );
    const start = indices.length;
    indices.push(start, start + 1, start + 2);
  }
  positions.push(0, 1.2, 0, 0.1, 1.2, 0, 0, 1.3, 0);
  const start = indices.length;
  indices.push(start, start + 1, start + 2);

  const geometry = new BufferGeometry();
  geometry.setAttribute("position", new Float32BufferAttribute(positions, 3));
  geometry.setIndex(indices);
  return geometry;
}

describe("removeWheelComponents", () => {
  it("removes disconnected wheel pieces near the anchors and preserves other car geometry", () => {
    const geometry = makeGeometry();
    const filtered = removeWheelComponents(geometry, new Matrix4(), anchors, 4.2);

    expect(filtered?.getIndex()?.count).toBe(3);
    expect(geometry.getIndex()?.count).toBe(15);
    filtered?.dispose();
    geometry.dispose();
  });

  it("leaves geometry unchanged when no component matches a wheel anchor", () => {
    const geometry = new BufferGeometry();
    geometry.setAttribute(
      "position",
      new Float32BufferAttribute([0, 1.2, 0, 0.1, 1.2, 0, 0, 1.3, 0], 3),
    );
    geometry.setIndex([0, 1, 2]);

    expect(removeWheelComponents(geometry, new Matrix4(), anchors, 4.2)).toBeNull();
    geometry.dispose();
  });
});
