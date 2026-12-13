import { beforeEach, describe, expect, it, vi } from "vitest";

import { downloadFile } from "@/lib/native/download";

const mocks = vi.hoisted(() => ({
  isNativePlatform: vi.fn(),
  writeFile: vi.fn(),
  share: vi.fn(),
}));

vi.mock("@/lib/native/auth-storage", () => ({
  isNativePlatform: mocks.isNativePlatform,
}));

vi.mock("@capacitor/filesystem", () => ({
  Directory: { Cache: "CACHE" },
  Filesystem: { writeFile: mocks.writeFile },
}));

vi.mock("@capacitor/share", () => ({
  Share: { share: mocks.share },
}));

describe("downloadFile on native platforms", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.isNativePlatform.mockReturnValue(true);
    mocks.writeFile.mockResolvedValue({ uri: "file:///cache/onlywheels-data.pdf" });
    mocks.share.mockResolvedValue({ activityType: "" });
  });

  it("writes the PDF to cache and opens the native share sheet", async () => {
    await downloadFile(new Blob(["%PDF-1.4"], { type: "application/pdf" }), "onlywheels-data.pdf");

    expect(mocks.writeFile).toHaveBeenCalledWith({
      path: "onlywheels-data.pdf",
      data: "JVBERi0xLjQ=",
      directory: "CACHE",
    });
    expect(mocks.share).toHaveBeenCalledWith({
      title: "onlywheels-data.pdf",
      files: ["file:///cache/onlywheels-data.pdf"],
      dialogTitle: "onlywheels-data.pdf",
    });
  });

  it("surfaces file-write failures without trying to share a missing file", async () => {
    const error = new Error("storage unavailable");
    mocks.writeFile.mockRejectedValue(error);

    await expect(downloadFile(new Blob(["data"]), "onlywheels-data.json")).rejects.toBe(error);
    expect(mocks.share).not.toHaveBeenCalled();
  });
});
