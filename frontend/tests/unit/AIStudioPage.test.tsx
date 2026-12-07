import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { Generation, StudioInfo } from "@/features/ai-studio";
import { AIStudioPage } from "@/routes/AIStudioPage";

const state = vi.hoisted(() => ({
  info: null as StudioInfo | null,
  generations: [] as Generation[],
  generationQueryEnabled: true,
  garageVehicles: [] as Array<{
    id: string;
    generation: {
      name: string;
      year_from: number;
      year_to: number | null;
      make: { name: string };
      model: { name: string };
    };
    nickname: string;
    is_default: boolean;
  }>,
  create: vi.fn(),
  sendChat: vi.fn(),
  remove: vi.fn(),
  retry: vi.fn(),
}));

vi.mock("@/features/ai-studio", () => ({
  isActive: (status: string) => status === "queued" || status === "running",
  useStudioInfo: () => ({ data: state.info, isPending: false }),
  useGenerations: (enabled = true) => {
    state.generationQueryEnabled = enabled;
    return { data: state.generations, isError: false };
  },
  useCreateGeneration: () => ({ mutate: state.create, isPending: false }),
  useSendChatMessage: () => ({ mutate: state.sendChat, isPending: false }),
  useDeleteGeneration: () => ({ mutate: state.remove, isPending: false }),
  useRetryGeneration: () => ({ mutate: state.retry, isPending: false }),
  usePrivateImage: (url: string | null) => ({ src: url ? `blob:${url}` : null, isError: false }),
}));

vi.mock("@/features/vehicle", () => ({
  useMyVehicles: () => ({ data: state.garageVehicles, isPending: false, isError: false }),
  vehicleLabel: (generation: {
    make: { name: string };
    model: { name: string };
    name: string;
    year_from: number;
    year_to: number | null;
  }) => `${generation.make.name} ${generation.model.name} ${generation.name} (${generation.year_from}–${generation.year_to ?? "present"})`,
}));

vi.mock("@/features/catalog", () => {
  const variant = {
    id: "wheel-variant",
    finish: "black",
    diameter_in: 18,
    width_in: "8.0",
    pcd: "5x112",
    et_mm: 35,
    price: "1890.00",
  };
  const product = {
    id: "wheel-product",
    slug: "bbs-ch-r",
    type: "wheel",
    name: "CH-R",
    brand: { name: "BBS" },
    style: "mesh",
    image: "/wheel.jpg",
    min_price: "1890.00",
    cheapest_variant: variant,
    variants: [variant],
  };

  return {
    ProductPhoto: ({ src }: { src: string | null }) => <img src={src ?? undefined} alt="" />,
    useProducts: () => ({ data: { results: [product], next: null }, isPending: false, isError: false }),
    useProduct: (slug: string) => ({
      data: slug ? product : undefined,
      isPending: false,
      isError: false,
    }),
    variantSummary: () => '18" · 8J · 5×112 · ET35',
  };
});

const INFO: StudioInfo = {
  enabled: true,
  supports_text_to_image: true,
  chat_enabled: false,
  daily_limit: 10,
  remaining_today: 3,
  max_upload_bytes: 1024,
  retention_days: 30,
  scenes: [
    { value: "city_night", label: "City at night" },
    { value: "studio", label: "Studio" },
  ],
  styles: [{ value: "photo", label: "Photorealistic" }],
};

function generation(fields: Partial<Generation>): Generation {
  return {
    id: "11111111-2222-3333-4444-555555555555",
    status: "done",
    scene: "city_night",
    style: "photo",
    variant: null,
    variant_name: null,
    error: "",
    input_url: "/api/v1/ai/generations/1/input/",
    result_url: "/api/v1/ai/generations/1/result/",
    created_at: "2026-01-01T12:00:00Z",
    finished_at: "2026-01-01T12:01:00Z",
    ...fields,
  };
}

function renderPage(path = "/ai-studio") {
  render(
    <MemoryRouter initialEntries={[path]}>
      <AIStudioPage />
    </MemoryRouter>,
  );
}

const photo = (type = "image/jpeg", size = 10) => new File([new Uint8Array(size)], "car.jpg", { type });

beforeEach(() => {
  URL.createObjectURL = vi.fn(() => "blob:preview");
  URL.revokeObjectURL = vi.fn();
  state.info = { ...INFO };
  state.generations = [];
  state.generationQueryEnabled = true;
  state.garageVehicles = [];
  state.create.mockReset();
  state.sendChat.mockReset();
  state.remove.mockReset();
  state.retry.mockReset();
});

describe("AIStudioPage", () => {
  it("explains when the studio is switched off", () => {
    state.info = { ...INFO, enabled: false };
    renderPage();
    expect(screen.getByText("AI Studio nu este disponibil momentan")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Generează imaginea/ })).not.toBeInTheDocument();
  });

  it("uploads a photo with the chosen wheel, scene and style", async () => {
    renderPage("/ai-studio?variant=v-1&wheel=BBS%20CH-R%2019%22");
    expect(screen.getByText('BBS CH-R 19"')).toBeInTheDocument();
    expect(screen.getByText("Mai ai 3 din 10 generări azi.")).toBeInTheDocument();

    const file = photo();
    await userEvent.upload(screen.getByLabelText("Fotografia mașinii"), file);
    await userEvent.selectOptions(screen.getByLabelText("Decor"), "studio");
    await userEvent.click(screen.getByRole("button", { name: /Generează imaginea/ }));

    expect(state.create).toHaveBeenCalledWith(
      { image: file, scene: "studio", style: "photo", variant: "v-1" },
      expect.anything(),
    );
  });

  it("starts a fitment chat with the default Garage car and an example question", async () => {
    state.info = { ...INFO, chat_enabled: true };
    state.garageVehicles = [
      {
        id: "garage-car",
        generation: {
          name: "G20",
          year_from: 2019,
          year_to: null,
          make: { name: "BMW" },
          model: { name: "Seria 3" },
        },
        nickname: "Daily",
        is_default: true,
      },
      {
        id: "garage-car-2",
        generation: {
          name: "E210",
          year_from: 2018,
          year_to: null,
          make: { name: "Toyota" },
          model: { name: "Corolla" },
        },
        nickname: "Family",
        is_default: false,
      },
    ];
    renderPage("/ai-studio?variant=wheel-variant&wheel=BBS%20CH-R%2018%22");

    expect(screen.getByRole("group", { name: "Mod AI Studio" })).toHaveTextContent("/");
    await userEvent.click(screen.getByRole("button", { name: "Întreabă despre mașina și jantele mele" }));
    expect(screen.queryByRole("heading", { name: "Imaginile tale" })).not.toBeInTheDocument();
    expect(state.generationQueryEnabled).toBe(false);
    expect(screen.queryByLabelText("Alege o mașină salvată")).not.toBeInTheDocument();
    const vehicleSelector = screen.getByLabelText("Alege mașina pentru această conversație");
    expect(vehicleSelector).toHaveValue("garage-car");
    await userEvent.selectOptions(vehicleSelector, "garage-car-2");
    expect(vehicleSelector).toHaveValue("garage-car-2");
    expect(screen.getByText("Mașina din Garaj folosită în chat:")).toBeInTheDocument();
    const chat = screen.getByRole("region", { name: "Întreabă despre mașina mea" });
    expect(within(chat).getByText('BBS CH-R 18"')).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Schimbă janta" }));
    expect(screen.getByRole("dialog", { name: "Alege o jantă" })).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");

    const exampleQuestion = "Ce dimensiuni de jante se potrivesc mașinii mele?";
    await userEvent.click(screen.getByRole("button", { name: exampleQuestion }));

    expect(state.sendChat).toHaveBeenCalledWith(
      {
        vehicle: "garage-car-2",
        variant: "wheel-variant",
        messages: [{ role: "user", content: exampleQuestion }],
      },
      expect.objectContaining({ onSuccess: expect.any(Function), onError: expect.any(Function) }),
    );
    expect(screen.getByText(exampleQuestion)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Șterge conversația" }));
    expect(within(chat).getAllByText(exampleQuestion)).toHaveLength(1);
    expect(within(chat).getByRole("group", { name: "Întrebări exemplu" })).toBeInTheDocument();
  });

  it("shows a simple Garage car label when there is only one saved car", async () => {
    state.info = { ...INFO, chat_enabled: true };
    state.garageVehicles = [
      {
        id: "garage-car",
        generation: {
          name: "G20",
          year_from: 2019,
          year_to: null,
          make: { name: "BMW" },
          model: { name: "Seria 3" },
        },
        nickname: "Daily",
        is_default: true,
      },
    ];
    renderPage();

    await userEvent.click(screen.getByRole("button", { name: "Întreabă despre mașina și jantele mele" }));

    expect(screen.queryByLabelText("Alege mașina pentru această conversație")).not.toBeInTheDocument();
    expect(screen.getByText("Folosim mașina ta din Garaj: Daily · BMW Seria 3 G20 (2019–present)")).toBeInTheDocument();
  });

  it("generates from a saved Garage car and optional description without a photo", async () => {
    state.garageVehicles = [
      {
        id: "garage-car",
        generation: {
          name: "G20",
          year_from: 2019,
          year_to: null,
          make: { name: "BMW" },
          model: { name: "Seria 3" },
        },
        nickname: "Daily",
        is_default: true,
      },
    ];
    renderPage();

    await userEvent.click(screen.getByRole("radio", { name: /Folosește o mașină din Garajul meu/ }));
    await userEvent.type(screen.getByLabelText("Descrie mașina (opțional)"), "lowered suspension");
    await userEvent.click(screen.getByRole("button", { name: /Generează imaginea/ }));

    expect(state.create).toHaveBeenCalledWith(
      {
        vehicle: "garage-car",
        car_description: "lowered suspension",
        scene: "city_night",
        style: "photo",
        variant: null,
      },
      expect.anything(),
    );
    expect(screen.queryByLabelText("Fotografia mașinii")).not.toBeInTheDocument();
  });

  it("links to My Garage when the user has no saved cars", async () => {
    renderPage();
    await userEvent.click(screen.getByRole("radio", { name: /Folosește o mașină din Garajul meu/ }));

    expect(screen.getByRole("link", { name: "Adaugă o mașină în Garajul meu" })).toHaveAttribute(
      "href",
      "/account/garage",
    );
    expect(screen.getByRole("button", { name: /Generează imaginea/ })).toBeDisabled();
    expect(screen.queryByLabelText("Descrie mașina (opțional)")).not.toBeInTheDocument();
  });

  it("chooses a catalogue wheel without losing the uploaded car photo", async () => {
    renderPage();
    const file = photo();
    await userEvent.upload(screen.getByLabelText("Fotografia mașinii"), file);
    await userEvent.click(screen.getByRole("button", { name: "Alege din catalog" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Alege dimensiunea și finisajul" }));
    expect(screen.getByRole("heading", { name: "Alege dimensiunea și finisajul" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /18" · 8J · 5×112 · ET35/ }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Previzualizare fotografie" })).toHaveAttribute("src", "blob:preview");
    expect(screen.getByText('BBS CH-R 18" · 8J · 5×112 · ET35 · Negru')).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /Generează imaginea/ }));
    expect(state.create).toHaveBeenCalledWith(
      { image: file, scene: "city_night", style: "photo", variant: "wheel-variant" },
      expect.anything(),
    );
  });

  it("rejects unsupported or oversized files before uploading", async () => {
    renderPage();
    const input = screen.getByLabelText("Fotografia mașinii");
    fireEvent.change(input, { target: { files: [photo("image/gif")] } });
    expect(screen.getByRole("alert")).toHaveTextContent("Alege o fotografie JPEG, PNG sau WebP.");

    fireEvent.change(input, { target: { files: [photo("image/png", 4096)] } });
    expect(screen.getByRole("alert")).toHaveTextContent("Fotografia este prea mare");

    await userEvent.click(screen.getByRole("button", { name: /Generează imaginea/ }));
    expect(state.create).not.toHaveBeenCalled();
  });

  it("blocks generating once the daily limit is used", () => {
    state.info = { ...INFO, remaining_today: 0 };
    renderPage();
    expect(screen.getByText("Ai folosit toate generările de azi. Revino mâine.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Generează imaginea/ })).toBeDisabled();
  });

  it("labels results as illustrative and offers download and delete", async () => {
    state.generations = [generation({ variant_name: "BBS CH-R" })];
    renderPage();
    expect(screen.getByText("Ilustrație AI")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Imagine generată cu AI" })).toHaveAttribute(
      "src",
      "blob:/api/v1/ai/generations/1/result/",
    );
    expect(screen.getByRole("link", { name: /Descarcă/ })).toHaveAttribute("download");
    await userEvent.click(screen.getByRole("button", { name: /Șterge/ }));
    expect(state.remove).toHaveBeenCalledWith(generation({}).id, expect.anything());
  });

  it("opens a full-size preview with download and closes it with Escape", async () => {
    state.generations = [generation({})];
    renderPage();

    await userEvent.click(screen.getByRole("button", { name: "Vezi imaginea la dimensiune completă" }));

    const dialog = screen.getByRole("dialog", { name: "Previzualizare imagine" });
    expect(within(dialog).getByRole("img", { name: "Imagine generată cu AI" })).toHaveAttribute(
      "src",
      "blob:/api/v1/ai/generations/1/result/",
    );
    expect(within(dialog).getByRole("link", { name: "Descarcă" })).toHaveAttribute("download");

    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("shows progress for running jobs and retry for failed ones", async () => {
    state.generations = [
      generation({ id: "a", status: "running", result_url: null }),
      generation({ id: "b", status: "failed", result_url: null, error: "Filtrul de siguranță a respins imaginea." }),
    ];
    renderPage();
    expect(screen.getByText("Se generează…")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Filtrul de siguranță");
    expect(screen.queryByText("Ilustrație AI")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Reîncearcă/ }));
    expect(state.retry).toHaveBeenCalledWith("b", expect.anything());
  });
});
