import {
  ArrowLeft,
  CarFront,
  ChevronRight,
  Disc3,
  Download,
  ImagePlus,
  Loader2,
  MessageCircle,
  RotateCcw,
  Send,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { useEffect, useId, useRef, useState, type FormEvent, type RefObject } from "react";
import { createPortal } from "react-dom";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router";
import { toast } from "sonner";

import { getApiError, getErrorMessage } from "@/api/errors";
import { PageLoader } from "@/components/PageLoader";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/native-select";
import {
  ProductPhoto,
  useProduct,
  useProducts,
  variantSummary,
  type ProductListItem,
} from "@/features/catalog";
import {
  isActive,
  useCreateGeneration,
  useDeleteGeneration,
  useGenerations,
  usePrivateImage,
  useRetryGeneration,
  useSendChatMessage,
  useStudioInfo,
  type ChatMessage,
  type Generation,
  type StudioInfo,
} from "@/features/ai-studio";
import { formatPrice } from "@/lib/format";
import { useLocale } from "@/lib/useLocale";
import { cn } from "@/lib/utils";
import { useMyVehicles, vehicleLabel } from "@/features/vehicle";

const ACCEPTED = ["image/jpeg", "image/png", "image/webp"];

export function AIStudioPage() {
  const { t } = useTranslation();
  const info = useStudioInfo();
  const [mode, setMode] = useState<"generate" | "ask">("generate");
  const chatViewActive = Boolean(
    info.data?.chat_enabled && (mode === "ask" || !info.data.enabled),
  );
  const showHistory = !chatViewActive;
  const generations = useGenerations(showHistory);

  if (info.isPending) return <PageLoader />;

  return (
    <section className="container-page py-10">
      <header className="mb-8 flex flex-wrap items-start justify-between gap-x-6 gap-y-4">
        <h1 className="heading-display min-w-0 flex-1 text-4xl md:text-5xl">
          {t("pages.aiStudio.title")}
          <span className="ml-2 inline-block align-baseline font-sans text-xs font-medium tracking-normal text-muted-foreground normal-case">
            {t("pages.aiStudio.poweredBy")}
          </span>
        </h1>
        {info.data?.enabled && info.data.chat_enabled && (
          <div
            role="group"
            aria-label={t("aiStudio.modeSwitch")}
            className="ml-auto inline-flex w-full max-w-full items-center justify-center gap-1 rounded-xl border border-cyan-300/25 bg-slate-950/90 p-1.5 shadow-[0_0_28px_-10px_rgba(34,211,238,0.55)] ring-1 ring-cyan-200/10 backdrop-blur-md sm:w-fit"
          >
            <button
              type="button"
              aria-pressed={mode === "generate"}
              onClick={() => setMode("generate")}
              className={cn(
                "flex min-h-11 min-w-0 flex-1 items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-bold transition-all focus-visible:ring-2 focus-visible:ring-cyan-200 focus-visible:outline-none sm:flex-none sm:px-4",
                mode === "generate"
                  ? "bg-gradient-to-r from-cyan-300 via-sky-400 to-blue-500 text-slate-950 shadow-[0_0_18px_rgba(34,211,238,0.4)]"
                  : "text-slate-300 hover:bg-cyan-300/10 hover:text-cyan-100",
              )}
            >
              <ImagePlus aria-hidden />
              {t("aiStudio.generate")}
            </button>
            <span aria-hidden="true" className="shrink-0 px-0.5 text-lg font-light text-cyan-200/70">
              /
            </span>
            <button
              type="button"
              aria-pressed={mode === "ask"}
              onClick={() => setMode("ask")}
              className={cn(
                "flex min-h-11 min-w-0 flex-1 items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-bold transition-all focus-visible:ring-2 focus-visible:ring-fuchsia-200 focus-visible:outline-none sm:flex-none sm:px-4",
                mode === "ask"
                  ? "bg-gradient-to-r from-violet-400 via-fuchsia-400 to-cyan-300 text-slate-950 shadow-[0_0_18px_rgba(217,70,239,0.4)]"
                  : "text-slate-300 hover:bg-fuchsia-300/10 hover:text-fuchsia-100",
              )}
            >
              <MessageCircle aria-hidden />
              {t("aiStudio.askAboutCar")}
            </button>
          </div>
        )}
      </header>

      <div className={cn("grid gap-8", showHistory ? "lg:grid-cols-[minmax(0,420px)_1fr]" : "grid-cols-1")}>
        {info.data?.enabled || info.data?.chat_enabled ? (
          <StudioPanel info={info.data} mode={mode} />
        ) : (
          <div role="status" className="h-fit rounded-2xl border border-border bg-card p-6 text-sm text-muted-foreground">
            <p className="font-semibold text-foreground">{t("aiStudio.unavailableTitle")}</p>
            <p className="mt-2">{t("aiStudio.unavailable")}</p>
          </div>
        )}

        {showHistory && (
          <div>
            <h2 className="mb-4 text-lg font-bold">{t("aiStudio.history")}</h2>
            {generations.isError && <p className="text-sm text-destructive">{t("aiStudio.loadError")}</p>}
            {generations.data?.length === 0 && <p className="text-sm text-muted-foreground">{t("aiStudio.empty")}</p>}
            <ul className="grid gap-4 sm:grid-cols-2">
              {generations.data?.map((generation) => (
                <GenerationCard key={generation.id} generation={generation} />
              ))}
            </ul>
          </div>
        )}
      </div>
    </section>
  );
}

function StudioPanel({ info, mode }: { info: StudioInfo; mode: "generate" | "ask" }) {
  return (
    <div className="flex h-fit flex-col gap-4">
      {info.enabled && (
        <div hidden={info.chat_enabled && mode !== "generate"}>
          <GenerationForm info={info} />
        </div>
      )}
      {info.chat_enabled && (
        <div hidden={info.enabled && mode !== "ask"}>
          <CarChat />
        </div>
      )}
    </div>
  );
}

function GenerationForm({ info }: { info: StudioInfo }) {
  const { t } = useTranslation();
  const ids = {
    photo: useId(),
    photoSource: useId(),
    garageSource: useId(),
    vehicle: useId(),
    carDescription: useId(),
    scene: useId(),
    style: useId(),
    error: useId(),
  };
  const [searchParams, setSearchParams] = useSearchParams();
  const variant = searchParams.get("variant");
  const wheelName = searchParams.get("wheel");
  const [source, setSource] = useState<"photo" | "garage">("photo");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [vehicleId, setVehicleId] = useState("");
  const [carDescription, setCarDescription] = useState("");
  const [scene, setScene] = useState(info.scenes[0]?.value ?? "");
  const [style, setStyle] = useState(info.styles[0]?.value ?? "");
  const [error, setError] = useState<string | null>(null);
  const [wheelPickerOpen, setWheelPickerOpen] = useState(false);
  const wheelPickerTriggerRef = useRef<HTMLButtonElement>(null);
  const create = useCreateGeneration();
  const garageMode = source === "garage";
  const vehicles = useMyVehicles(garageMode && info.supports_text_to_image);
  const noneLeft = info.remaining_today <= 0;
  const garageUnavailable =
    garageMode && (vehicles.isPending || vehicles.isError || vehicles.data?.length === 0);

  useEffect(() => {
    const savedVehicles = vehicles.data;
    if (!savedVehicles?.length) return;
    setVehicleId((current) =>
      savedVehicles.some((vehicle) => vehicle.id === current)
        ? current
        : (savedVehicles.find((vehicle) => vehicle.is_default)?.id ?? savedVehicles[0].id),
    );
  }, [vehicles.data]);

  useEffect(() => {
    if (garageMode && scene === "keep_background") {
      setScene(info.scenes.find((option) => option.value !== "keep_background")?.value ?? "");
    }
  }, [garageMode, info.scenes, scene]);

  useEffect(() => {
    if (!file) {
      setPreview(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  const pickFile = (picked: File | undefined) => {
    setError(null);
    if (!picked) return setFile(null);
    if (!ACCEPTED.includes(picked.type)) {
      setFile(null);
      return setError(t("aiStudio.wrongType"));
    }
    if (picked.size > info.max_upload_bytes) {
      setFile(null);
      return setError(t("aiStudio.tooLarge", { mb: Math.round(info.max_upload_bytes / 1024 / 1024) }));
    }
    setFile(picked);
  };

  const clearWheel = () => {
    const next = new URLSearchParams(searchParams);
    next.delete("variant");
    next.delete("wheel");
    setSearchParams(next, { replace: true });
  };

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!garageMode && !file) return setError(t("aiStudio.choosePhoto"));
    if (garageMode && !vehicleId) return setError(t("aiStudio.chooseGarageVehicle"));
    setError(null);
    const request = garageMode
      ? { vehicle: vehicleId, car_description: carDescription.trim(), scene, style, variant }
      : file
        ? { image: file, scene, style, variant }
        : null;
    if (!request) return setError(t("aiStudio.choosePhoto"));
    create.mutate(
      request,
      {
        onSuccess: () => {
          if (!garageMode) setFile(null);
          toast.success(t("aiStudio.queued"));
        },
        onError: (err) => {
          const fields = getApiError(err)?.fields;
          const fieldMessage = fields && Object.values(fields).flat()[0];
          setError(typeof fieldMessage === "string" ? fieldMessage : getErrorMessage(err, t("auth.genericError")));
        },
      },
    );
  };

  return (
    <form onSubmit={onSubmit} className="flex h-fit flex-col gap-5 rounded-2xl border border-border bg-card p-6" noValidate>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-sm font-medium">{t("aiStudio.sourceTitle")}</legend>
        <div className={cn("grid gap-2", info.supports_text_to_image && "sm:grid-cols-2")}>
          <label
            htmlFor={ids.photoSource}
            className={cn(
              "flex cursor-pointer items-center gap-2.5 rounded-lg border px-2.5 py-2 text-sm",
              source === "photo" ? "border-primary bg-primary/5" : "border-border",
            )}
          >
            <input
              id={ids.photoSource}
              type="radio"
              name="generation-source"
              value="photo"
              checked={source === "photo"}
              onChange={() => {
                setSource("photo");
                setError(null);
              }}
              className="shrink-0 accent-primary"
            />
            <span className="block leading-snug font-medium">{t("aiStudio.photoOption")}</span>
          </label>
          {info.supports_text_to_image && (
            <label
              htmlFor={ids.garageSource}
              className={cn(
                "flex cursor-pointer items-center gap-2.5 rounded-lg border px-2.5 py-2 text-sm",
                garageMode ? "border-primary bg-primary/5" : "border-border",
              )}
            >
              <input
                id={ids.garageSource}
                type="radio"
                name="generation-source"
                value="garage"
                checked={garageMode}
                onChange={() => {
                  setSource("garage");
                  setError(null);
                }}
                className="shrink-0 accent-primary"
              />
              <span className="block leading-snug font-medium">{t("aiStudio.garageOption")}</span>
            </label>
          )}
        </div>
      </fieldset>

      {garageMode ? (
        <div className="flex flex-col gap-4">
          {vehicles.isPending ? (
            <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="size-4 animate-spin" aria-hidden />
              {t("aiStudio.loadingGarage")}
            </p>
          ) : vehicles.isError ? (
            <p role="alert" className="text-sm text-destructive">{t("aiStudio.garageLoadError")}</p>
          ) : vehicles.data?.length ? (
            <>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor={ids.vehicle}>{t("aiStudio.chooseGarageVehicle")}</Label>
                <NativeSelect id={ids.vehicle} value={vehicleId} onChange={(event) => setVehicleId(event.target.value)}>
                  {vehicles.data.map((vehicle) => (
                    <option key={vehicle.id} value={vehicle.id}>
                      {vehicle.nickname
                        ? `${vehicle.nickname} · ${vehicleLabel(vehicle.generation, t("vehicle.present"))}`
                        : vehicleLabel(vehicle.generation, t("vehicle.present"))}
                    </option>
                  ))}
                </NativeSelect>
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor={ids.carDescription}>{t("aiStudio.carDescription")}</Label>
                <textarea
                  id={ids.carDescription}
                  value={carDescription}
                  onChange={(event) => setCarDescription(event.target.value)}
                  maxLength={500}
                  rows={3}
                  placeholder={t("aiStudio.carDescriptionHint")}
                  className="w-full resize-y rounded-md border border-input bg-[#15171b] px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
                />
              </div>
            </>
          ) : (
            <p className="rounded-lg border border-border p-3 text-sm text-muted-foreground">
              {t("aiStudio.noGarageVehicles")}{" "}
              <Link to="/account/garage" className="font-medium text-primary underline underline-offset-4">
                {t("aiStudio.openGarage")}
              </Link>
            </p>
          )}
        </div>
      ) : (
        <div className="flex flex-col gap-2">
          <Label htmlFor={ids.photo}>{t("aiStudio.photo")}</Label>
          <label
            htmlFor={ids.photo}
            className="flex aspect-video cursor-pointer items-center justify-center overflow-hidden rounded-xl border border-dashed border-white/20 bg-[#15171b] text-sm text-muted-foreground hover:border-white/40"
          >
            {preview ? (
              <img src={preview} alt={t("aiStudio.preview")} className="size-full object-cover" />
            ) : (
              <span className="flex flex-col items-center gap-2 p-4 text-center">
                <ImagePlus className="size-6" aria-hidden />
                {t("aiStudio.photoHint")}
              </span>
            )}
          </label>
          <input
            id={ids.photo}
            type="file"
            accept={ACCEPTED.join(",")}
            className="sr-only"
            aria-describedby={error ? ids.error : undefined}
            onChange={(event) => pickFile(event.target.files?.[0])}
          />
        </div>
      )}

      <div className="flex flex-col gap-1.5">
        <span className="text-sm font-medium">{t("aiStudio.wheels")}</span>
        {variant ? (
          <p className="flex items-center justify-between gap-2 rounded-lg border border-border px-3 py-2 text-sm">
            <span className="min-w-0">{wheelName || t("aiStudio.selectedWheel")}</span>
            <button
              type="button"
              onClick={clearWheel}
              aria-label={t("aiStudio.clearWheel")}
              className="shrink-0 text-muted-foreground hover:text-foreground"
            >
              <X className="size-4" aria-hidden />
            </button>
          </p>
        ) : (
          <p className="text-sm text-muted-foreground">{t("aiStudio.anyWheels")}</p>
        )}
        <Button
          type="button"
          variant="secondary"
          className="h-16 w-full justify-between px-4 text-left"
          ref={wheelPickerTriggerRef}
          aria-expanded={wheelPickerOpen}
          onClick={() => setWheelPickerOpen((open) => !open)}
        >
          <span className="flex items-center gap-3">
            <Disc3 className="size-6 text-primary" aria-hidden />
            <span>{wheelPickerOpen ? t("aiStudio.closeWheelPicker") : t("aiStudio.pickWheels")}</span>
          </span>
          <ChevronRight
            className={cn("size-5 text-muted-foreground transition-transform", wheelPickerOpen && "rotate-90")}
            aria-hidden
          />
        </Button>
        {wheelPickerOpen && (
          <WheelPicker
            triggerRef={wheelPickerTriggerRef}
            onClose={() => setWheelPickerOpen(false)}
            onSelect={(id, name) => {
              const next = new URLSearchParams(searchParams);
              next.set("variant", id);
              next.set("wheel", name);
              setSearchParams(next, { replace: true });
              setWheelPickerOpen(false);
            }}
          />
        )}
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={ids.scene}>{t("aiStudio.scene")}</Label>
          <NativeSelect id={ids.scene} value={scene} onChange={(e) => setScene(e.target.value)}>
            {info.scenes.filter((option) => !garageMode || option.value !== "keep_background").map((option) => (
              <option key={option.value} value={option.value}>
                {t(`aiStudio.scenes.${option.value}`, { defaultValue: option.label })}
              </option>
            ))}
          </NativeSelect>
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={ids.style}>{t("aiStudio.style")}</Label>
          <NativeSelect id={ids.style} value={style} onChange={(e) => setStyle(e.target.value)}>
            {info.styles.map((option) => (
              <option key={option.value} value={option.value}>
                {t(`aiStudio.styles.${option.value}`, { defaultValue: option.label })}
              </option>
            ))}
          </NativeSelect>
        </div>
      </div>

      {error && (
        <p id={ids.error} role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}

      <p className="text-sm text-muted-foreground" aria-live="polite">
        {noneLeft
          ? t("aiStudio.quotaUsed")
          : t("aiStudio.quota", { remaining: info.remaining_today, limit: info.daily_limit })}
      </p>
      <Button type="submit" size="lg" disabled={create.isPending || noneLeft || garageUnavailable}>
        {create.isPending ? <Loader2 className="animate-spin" aria-hidden /> : <Sparkles aria-hidden />}
        {t("aiStudio.generate")}
      </Button>
      <p className="text-xs text-muted-foreground">
        {t(garageMode ? "aiStudio.garagePrivacy" : "aiStudio.privacy", { days: info.retention_days })}
      </p>
    </form>
  );
}

function CarChat() {
  const { t } = useTranslation();
  const vehicleSelectId = useId();
  const vehicles = useMyVehicles();
  const [searchParams, setSearchParams] = useSearchParams();
  const variant = searchParams.get("variant");
  const wheelName = searchParams.get("wheel");
  const [selectedVehicleId, setSelectedVehicleId] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [wheelPickerOpen, setWheelPickerOpen] = useState(false);
  const send = useSendChatMessage();
  const transcriptEndRef = useRef<HTMLDivElement>(null);
  const wheelPickerTriggerRef = useRef<HTMLButtonElement>(null);
  const vehicle =
    vehicles.data?.find((savedVehicle) => savedVehicle.id === selectedVehicleId) ??
    vehicles.data?.find((savedVehicle) => savedVehicle.is_default) ??
    vehicles.data?.[0];
  const vehicleId = vehicle?.id ?? "";

  useEffect(() => {
    const savedVehicles = vehicles.data;
    if (!savedVehicles?.length) {
      setSelectedVehicleId("");
      return;
    }
    setSelectedVehicleId((current) =>
      savedVehicles.some((savedVehicle) => savedVehicle.id === current)
        ? current
        : (savedVehicles.find((savedVehicle) => savedVehicle.is_default)?.id ?? savedVehicles[0].id),
    );
  }, [vehicles.data]);

  useEffect(() => {
    setMessages([]);
    setInput("");
    setError(null);
  }, [vehicleId, variant]);

  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView?.({ behavior: "smooth", block: "nearest" });
  }, [messages, send.isPending]);

  const sendMessage = (content: string) => {
    if (!content || !vehicleId || send.isPending) return;
    const previousMessages = messages;
    const nextMessages: ChatMessage[] = [...messages, { role: "user", content }];
    setMessages(nextMessages);
    setInput("");
    setError(null);
    send.mutate(
      { vehicle: vehicleId, variant, messages: nextMessages },
      {
        onSuccess: ({ reply }) => setMessages([...nextMessages, { role: "assistant", content: reply }]),
        onError: (err) => {
          setMessages(previousMessages);
          setInput(content);
          setError(getErrorMessage(err, t("auth.genericError")));
        },
      },
    );
  };

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    sendMessage(input.trim());
  };

  const clearChat = () => {
    if (send.isPending) return;
    setMessages([]);
    setInput("");
    setError(null);
  };

  const clearWheel = () => {
    const next = new URLSearchParams(searchParams);
    next.delete("variant");
    next.delete("wheel");
    setSearchParams(next, { replace: true });
  };

  return (
    <section
      className="flex min-h-[calc(100dvh-11rem)] flex-col gap-4 rounded-2xl border border-border bg-card p-5"
      aria-labelledby="ai-car-chat-title"
    >
      <header className="flex flex-col gap-1">
        <h2 id="ai-car-chat-title" className="text-lg font-bold">{t("aiStudio.chatTitle")}</h2>
        <p className="text-sm text-muted-foreground">{t("aiStudio.chatIntro")}</p>
        {vehicle && vehicles.data && vehicles.data.length > 1 ? (
          <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-cyan-100/80">
            <CarFront className="size-4 shrink-0 text-cyan-300" aria-hidden />
            <span>{t("aiStudio.chatVehicleContext")}</span>
            <Label htmlFor={vehicleSelectId} className="sr-only">{t("aiStudio.chatChooseVehicle")}</Label>
            <NativeSelect
              id={vehicleSelectId}
              value={vehicleId}
              disabled={send.isPending}
              onChange={(event) => setSelectedVehicleId(event.target.value)}
              className="min-h-8 w-full max-w-[24rem] border-cyan-300/25 bg-cyan-300/[0.06] py-1 text-xs text-cyan-50 sm:w-auto"
            >
              {vehicles.data.map((savedVehicle) => (
                <option key={savedVehicle.id} value={savedVehicle.id}>
                  {savedVehicle.nickname
                    ? `${savedVehicle.nickname} · ${vehicleLabel(savedVehicle.generation, t("vehicle.present"))}`
                    : vehicleLabel(savedVehicle.generation, t("vehicle.present"))}
                </option>
              ))}
            </NativeSelect>
          </div>
        ) : vehicle ? (
          <p className="mt-2 inline-flex items-center gap-2 text-xs text-cyan-100/80">
            <CarFront className="size-4 text-cyan-300" aria-hidden />
            {t("aiStudio.chatUsingVehicle", {
              vehicle: vehicle.nickname
                ? `${vehicle.nickname} · ${vehicleLabel(vehicle.generation, t("vehicle.present"))}`
                : vehicleLabel(vehicle.generation, t("vehicle.present")),
            })}
          </p>
        ) : null}
      </header>

      {vehicles.isPending ? (
        <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="size-4 animate-spin" aria-hidden />
          {t("aiStudio.loadingGarage")}
        </p>
      ) : vehicles.isError ? (
        <p role="alert" className="text-sm text-destructive">{t("aiStudio.garageLoadError")}</p>
      ) : vehicle ? (
        <>
          <div
            className="flex min-h-64 flex-1 flex-col gap-3 overflow-y-auto rounded-lg border border-border bg-background p-3"
            aria-live="polite"
            aria-label={t("aiStudio.chatTranscript")}
          >
            {messages.length === 0 ? (
              <div className="m-auto flex w-full max-w-lg flex-col items-center gap-3 py-3 text-center">
                <MessageCircle className="size-7 text-cyan-300" aria-hidden />
                <p className="text-sm text-muted-foreground">{t("aiStudio.chatEmpty")}</p>
                <div
                  role="group"
                  aria-label={t("aiStudio.chatExamples")}
                  className="flex flex-wrap justify-center gap-2"
                >
                  {[
                    "chatExampleFitment",
                    "chatExampleBoltPattern",
                    "chatExampleSelectedWheel",
                    "chatExampleTyres",
                  ].map((key) => (
                    <button
                      key={key}
                      type="button"
                      disabled={send.isPending}
                      onClick={() => sendMessage(t(`aiStudio.${key}`))}
                      className="rounded-full border border-cyan-300/25 bg-cyan-300/[0.06] px-3 py-2 text-left text-xs text-cyan-50 transition-colors hover:border-cyan-200/60 hover:bg-cyan-300/15 focus-visible:ring-2 focus-visible:ring-cyan-200 focus-visible:outline-none disabled:opacity-50"
                    >
                      {t(`aiStudio.${key}`)}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((message, index) => (
                <div
                  key={`${index}-${message.role}`}
                  className={cn(
                    "max-w-[90%] whitespace-pre-wrap rounded-xl px-3 py-2 text-sm",
                    message.role === "user"
                      ? "ml-auto bg-primary text-primary-foreground"
                      : "mr-auto bg-muted text-foreground",
                  )}
                >
                  <span className="mb-1 block text-xs font-semibold opacity-75">
                    {t(message.role === "user" ? "aiStudio.chatYou" : "aiStudio.chatAssistant")}
                  </span>
                  {message.content}
                </div>
              ))
            )}
            {send.isPending && (
              <p role="status" className="mr-auto flex items-center gap-2 text-sm text-muted-foreground">
                <Loader2 className="size-4 animate-spin" aria-hidden />
                {t("aiStudio.chatThinking")}
              </p>
            )}
            <div ref={transcriptEndRef} />
          </div>

          <form onSubmit={onSubmit} className="flex flex-col gap-2">
            {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                ref={wheelPickerTriggerRef}
                aria-expanded={wheelPickerOpen}
                disabled={send.isPending}
                onClick={() => setWheelPickerOpen((open) => !open)}
              >
                <Disc3 aria-hidden />
                {t(variant ? "aiStudio.chatChangeWheel" : "aiStudio.chatChooseWheel")}
              </Button>
              {variant && (
                <span className="inline-flex max-w-full items-center gap-2 rounded-full border border-cyan-300/25 bg-cyan-300/[0.06] py-1 pl-3 pr-1 text-xs text-cyan-50">
                  <span className="truncate">{wheelName || t("aiStudio.selectedWheel")}</span>
                  <button
                    type="button"
                    aria-label={t("aiStudio.chatRemoveWheel")}
                    disabled={send.isPending}
                    onClick={clearWheel}
                    className="rounded-full p-1 text-cyan-100/70 hover:bg-cyan-200/10 hover:text-cyan-50 disabled:opacity-50"
                  >
                    <X className="size-3.5" aria-hidden />
                  </button>
                </span>
              )}
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="ml-auto"
                disabled={send.isPending || (!messages.length && !input && !error)}
                onClick={clearChat}
              >
                <RotateCcw aria-hidden />
                {t("aiStudio.chatClear")}
              </Button>
            </div>
            <div className="flex items-end gap-2">
              <Label htmlFor="ai-chat-input" className="sr-only">{t("aiStudio.chatInputLabel")}</Label>
              <textarea
                id="ai-chat-input"
                value={input}
                onChange={(event) => setInput(event.target.value)}
                maxLength={1000}
                rows={2}
                placeholder={t("aiStudio.chatPlaceholder")}
                className="min-h-12 min-w-0 flex-1 resize-y rounded-xl border border-input bg-[#15171b] px-3 py-3 text-sm text-foreground placeholder:text-muted-foreground focus-visible:ring-2 focus-visible:ring-cyan-300/60 focus-visible:outline-none"
              />
              <Button
                type="submit"
                size="icon"
                aria-label={t("aiStudio.chatSend")}
                title={t("aiStudio.chatSend")}
                disabled={!input.trim() || send.isPending}
              >
                {send.isPending ? <Loader2 className="animate-spin" aria-hidden /> : <Send aria-hidden />}
              </Button>
            </div>
          </form>
          {wheelPickerOpen && (
            <WheelPicker
              triggerRef={wheelPickerTriggerRef}
              onClose={() => setWheelPickerOpen(false)}
              onSelect={(id, name) => {
                const next = new URLSearchParams(searchParams);
                next.set("variant", id);
                next.set("wheel", name);
                setSearchParams(next, { replace: true });
                setWheelPickerOpen(false);
              }}
            />
          )}
          <p className="text-xs text-muted-foreground">{t("aiStudio.chatDisclaimer")}</p>
        </>
      ) : (
        <p className="rounded-lg border border-border p-3 text-sm text-muted-foreground">
          {t("aiStudio.chatNoVehicle")}{" "}
          <Link to="/account/garage" className="font-medium text-primary underline underline-offset-4">
            {t("aiStudio.openGarage")}
          </Link>
        </p>
      )}
    </section>
  );
}

function WheelPicker({
  onClose,
  onSelect,
  triggerRef,
}: {
  onClose: () => void;
  onSelect: (id: string, name: string) => void;
  triggerRef: RefObject<HTMLButtonElement | null>;
}) {
  const { t } = useTranslation();
  const searchId = useId();
  const titleId = useId();
  const dialogRef = useRef<HTMLDivElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const backRef = useRef<HTMLButtonElement>(null);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [selectedProduct, setSelectedProduct] = useState<ProductListItem | null>(null);
  const params = {
    type: "wheel",
    ...(search.trim() ? { search: search.trim() } : {}),
    ...(page > 1 ? { page: String(page) } : {}),
  };
  const products = useProducts(params);

  useEffect(() => {
    if (selectedProduct) backRef.current?.focus();
    else searchRef.current?.focus();
  }, [selectedProduct]);

  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    const trigger = triggerRef.current;
    document.body.style.overflow = "hidden";

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
        return;
      }
      if (event.key !== "Tab") return;

      const focusable = dialogRef.current?.querySelectorAll<HTMLElement>(
        'a[href], button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])',
      );
      if (!focusable?.length) {
        event.preventDefault();
        return;
      }

      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = previousOverflow;
      trigger?.focus();
    };
  }, [onClose, triggerRef]);

  return createPortal(
    <div
      className="fixed inset-0 z-[100] flex items-center justify-center bg-black/75 p-2 backdrop-blur-sm sm:p-6"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="flex max-h-[min(90dvh,900px)] w-full max-w-6xl flex-col overflow-hidden rounded-2xl border border-white/10 bg-background shadow-2xl"
      >
        <div className="flex items-start justify-between gap-4 border-b border-border p-4 sm:p-6">
          <div className="flex min-w-0 items-start gap-3">
            {selectedProduct && (
              <button
                ref={backRef}
                type="button"
                onClick={() => setSelectedProduct(null)}
                aria-label={t("aiStudio.backToWheelCatalog")}
                className="mt-0.5 rounded-md p-2 text-muted-foreground hover:bg-muted hover:text-foreground"
              >
                <ArrowLeft className="size-5" aria-hidden />
              </button>
            )}
            <div>
              <h2 id={titleId} className="font-display text-2xl font-bold">
                {selectedProduct ? t("aiStudio.chooseWheelVariantTitle") : t("aiStudio.wheelPicker")}
              </h2>
              <p className="mt-1 text-sm text-muted-foreground">
                {selectedProduct ? t("aiStudio.chooseWheelVariantHint") : t("aiStudio.wheelPickerHint")}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={t("aiStudio.closeWheelPicker")}
            className="rounded-md p-2 text-muted-foreground hover:bg-muted hover:text-foreground"
          >
            <X className="size-5" aria-hidden />
          </button>
        </div>

        <div className="flex min-h-0 flex-1 flex-col gap-4 p-4 sm:p-6">
          {selectedProduct ? (
            <div className="grid min-h-0 flex-1 place-items-center overflow-y-auto py-2">
              <WheelVariantSelection product={selectedProduct} onSelect={onSelect} />
            </div>
          ) : (
            <>
              <div>
                <Label htmlFor={searchId}>{t("aiStudio.searchWheels")}</Label>
                <input
                  ref={searchRef}
                  id={searchId}
                  type="search"
                  value={search}
                  onChange={(event) => {
                    setSearch(event.target.value);
                    setPage(1);
                  }}
                  className="mt-1.5 h-10 w-full rounded-lg border border-border bg-card px-3 text-sm outline-none focus-visible:border-primary"
                />
              </div>
              {products.isError && <p role="alert" className="text-sm text-destructive">{t("aiStudio.wheelLoadError")}</p>}
              {(products.isPending || products.isFetching) && (
                <p role="status" className="text-sm text-muted-foreground">{t("aiStudio.loadingWheels")}</p>
              )}
              {products.data?.results.length === 0 && (
                <p className="text-sm text-muted-foreground">{t("aiStudio.noWheels")}</p>
              )}
              {products.data && products.data.results.length > 0 && (
                <ul className="grid min-h-0 flex-1 gap-4 overflow-y-auto pb-1 sm:grid-cols-2 lg:grid-cols-3">
                  {products.data.results.map((product) => (
                    <li key={product.id}>
                      <WheelCatalogCard product={product} onChoose={() => setSelectedProduct(product)} />
                    </li>
                  ))}
                </ul>
              )}
              {(products.data?.next || page > 1) && (
                <div className="flex justify-between">
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    disabled={page <= 1 || products.isFetching}
                    onClick={() => setPage((value) => value - 1)}
                  >
                    {t("aiStudio.previousWheels")}
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    disabled={!products.data?.next || products.isFetching}
                    onClick={() => setPage((value) => value + 1)}
                  >
                    {t("aiStudio.nextWheels")}
                  </Button>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>,
    document.body,
  );
}

function WheelCatalogCard({
  product,
  onChoose,
}: {
  product: ProductListItem;
  onChoose: () => void;
}) {
  const { t } = useTranslation();
  const locale = useLocale();

  return (
    <article className="flex h-full flex-col overflow-hidden rounded-xl border border-border bg-card">
      <div className="aspect-[5/4] overflow-hidden bg-muted/30">
        <ProductPhoto
          src={product.image}
          type={product.type}
          finish={product.cheapest_variant?.finish}
          style={product.style}
          slug={product.slug}
          spin
          className="size-full"
        />
      </div>
      <div className="flex flex-1 flex-col gap-2 border-t border-border p-4">
        <p className="text-[10px] font-bold tracking-[0.18em] text-primary uppercase">{product.brand.name}</p>
        <h3 className="font-display text-lg leading-tight font-bold uppercase">{product.name}</h3>
        {product.cheapest_variant && (
          <p className="text-xs text-muted-foreground">{variantSummary(product.cheapest_variant, product.type)}</p>
        )}
        <p className="text-sm font-semibold">{formatPrice(product.min_price, locale)} <span className="font-normal text-muted-foreground">{t("catalog.unit.wheel")}</span></p>
        <Button
          type="button"
          size="sm"
          variant="secondary"
          className="mt-1 w-full"
          onClick={onChoose}
        >
          {t("aiStudio.expandWheelVariants")}
        </Button>
      </div>
    </article>
  );
}

function WheelVariantSelection({
  product: catalogueProduct,
  onSelect,
}: {
  product: ProductListItem;
  onSelect: (id: string, name: string) => void;
}) {
  const { t } = useTranslation();
  const locale = useLocale();
  const product = useProduct(catalogueProduct.slug);
  if (product.isPending) return <p role="status" className="text-sm text-muted-foreground">{t("aiStudio.loadingWheels")}</p>;
  if (product.isError || !product.data) {
    return <p role="alert" className="text-sm text-destructive">{t("aiStudio.wheelLoadError")}</p>;
  }

  return (
    <section className="grid w-full max-w-4xl items-center gap-6 md:grid-cols-2">
      <div className="mx-auto aspect-square w-full max-w-sm overflow-hidden rounded-xl border border-border bg-muted/30">
        <ProductPhoto
          src={product.data.image ?? catalogueProduct.image}
          type={product.data.type}
          finish={product.data.cheapest_variant?.finish}
          style={product.data.style}
          slug={product.data.slug}
          className="size-full"
        />
      </div>
      <div className="flex flex-col gap-3">
        <p className="text-[10px] font-bold tracking-[0.18em] text-primary uppercase">{product.data.brand.name}</p>
        <h3 className="font-display text-3xl font-bold uppercase">{product.data.name}</h3>
        {product.data.variants.length > 0 ? (
          <div className="grid gap-2">
            {product.data.variants.map((variant) => {
              const finish = variant.finish ? t(`catalog.finishes.${variant.finish}`) : "";
              const name = `${product.data.brand.name} ${product.data.name} ${variantSummary(variant, product.data.type)}${finish ? ` · ${finish}` : ""}`;
              return (
                <button
                  key={variant.id}
                  type="button"
                  onClick={() => onSelect(variant.id, name)}
                  className="flex items-center justify-between gap-3 rounded-lg border border-border bg-card px-4 py-3 text-left text-sm hover:border-primary focus-visible:border-primary focus-visible:outline-none"
                >
                  <span className="min-w-0">
                    <span className="block font-semibold">{variantSummary(variant, product.data.type)}</span>
                    {finish && <span className="mt-0.5 block text-muted-foreground">{finish}</span>}
                  </span>
                  <span className="shrink-0 font-semibold">{formatPrice(variant.price, locale)}</span>
                </button>
              );
            })}
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">{t("aiStudio.noWheelVariants")}</p>
        )}
      </div>
    </section>
  );
}

function GenerationCard({ generation }: { generation: Generation }) {
  const { t } = useTranslation();
  const input = usePrivateImage(generation.input_url);
  const result = usePrivateImage(generation.result_url);
  const remove = useDeleteGeneration();
  const retry = useRetryGeneration();
  const active = isActive(generation.status);
  const [previewOpen, setPreviewOpen] = useState(false);
  const previewTitleId = useId();
  const previewDialogRef = useRef<HTMLDivElement>(null);
  const previewTriggerRef = useRef<HTMLButtonElement>(null);
  const closePreviewRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!previewOpen) return;

    const previewTrigger = previewTriggerRef.current;
    closePreviewRef.current?.focus();
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setPreviewOpen(false);
        return;
      }
      if (event.key !== "Tab") return;

      const focusable = previewDialogRef.current?.querySelectorAll<HTMLElement>(
        'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])',
      );
      if (!focusable?.length) {
        event.preventDefault();
        return;
      }

      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      previewTrigger?.focus();
    };
  }, [previewOpen]);

  const onRetry = () =>
    retry.mutate(generation.id, {
      onSuccess: () => toast.success(t("aiStudio.queued")),
      onError: (err) => toast.error(getErrorMessage(err, t("auth.genericError"))),
    });
  const onDelete = () =>
    remove.mutate(generation.id, {
      onError: (err) => toast.error(getErrorMessage(err, t("auth.genericError"))),
    });

  return (
    <li className="flex flex-col overflow-hidden rounded-2xl border border-border bg-card">
      <figure className="relative aspect-video bg-[#15171b]">
        {result.src ? (
          <button
            ref={previewTriggerRef}
            type="button"
            onClick={() => setPreviewOpen(true)}
            aria-label={t("aiStudio.viewFullSize")}
            className="group relative size-full cursor-zoom-in"
          >
            <img src={result.src} alt={t("aiStudio.resultAlt")} className="size-full object-cover" />
            <span className="pointer-events-none absolute inset-0 flex items-center justify-center bg-black/0 text-sm font-semibold text-white opacity-0 transition group-hover:bg-black/35 group-hover:opacity-100 group-focus-visible:bg-black/35 group-focus-visible:opacity-100">
              {t("aiStudio.viewFullSize")}
            </span>
          </button>
        ) : input.src ? (
          <img src={input.src} alt={t("aiStudio.inputAlt")} className={cn("size-full object-cover", active && "opacity-50")} />
        ) : null}
        {active && (
          <span className="absolute inset-0 flex items-center justify-center gap-2 text-sm font-semibold">
            <Loader2 className="size-4 animate-spin" aria-hidden /> {t(`aiStudio.status.${generation.status}`)}
          </span>
        )}
        {result.src && (
          <figcaption className="pointer-events-none absolute bottom-2 left-2 rounded-full bg-black/70 px-2 py-0.5 text-[10px] font-bold tracking-wide uppercase">
            {t("aiStudio.illustrative")}
          </figcaption>
        )}
      </figure>
      <div className="flex flex-1 flex-col gap-2 p-4 text-sm">
        <p className="font-semibold">
          {t(`aiStudio.scenes.${generation.scene}`, { defaultValue: generation.scene })}
          {" · "}
          {t(`aiStudio.styles.${generation.style}`, { defaultValue: generation.style })}
        </p>
        {generation.variant_name && <p className="text-muted-foreground">{generation.variant_name}</p>}
        {!active && <p className="text-xs text-muted-foreground">{t(`aiStudio.status.${generation.status}`)}</p>}
        {generation.status === "failed" && generation.error && (
          <p role="alert" className="text-destructive">
            {generation.error}
          </p>
        )}
        <div className="mt-auto flex flex-wrap gap-2 pt-2">
          {result.src && (
            <Button asChild size="sm" variant="secondary">
              <a href={result.src} download={`onlywheels-ai-${generation.id.slice(0, 8)}`}>
                <Download aria-hidden /> {t("aiStudio.download")}
              </a>
            </Button>
          )}
          {generation.status === "failed" && generation.input_url && (
            <Button size="sm" variant="secondary" disabled={retry.isPending} onClick={onRetry}>
              <RotateCcw aria-hidden /> {t("aiStudio.retry")}
            </Button>
          )}
          <Button size="sm" variant="ghost" disabled={remove.isPending} onClick={onDelete}>
            <Trash2 aria-hidden /> {t("aiStudio.delete")}
          </Button>
        </div>
      </div>
      {previewOpen &&
        result.src &&
        createPortal(
          <div
            className="fixed inset-0 z-[100] flex items-center justify-center bg-black/90 p-4 backdrop-blur-sm"
            onMouseDown={(event) => {
              if (event.target === event.currentTarget) setPreviewOpen(false);
            }}
          >
            <div
              ref={previewDialogRef}
              role="dialog"
              aria-modal="true"
              aria-labelledby={previewTitleId}
              tabIndex={-1}
              className="flex max-h-[calc(100dvh-2rem)] w-full max-w-6xl flex-col gap-3 rounded-2xl border border-border bg-card p-4 shadow-2xl"
            >
              <div className="flex items-center justify-between gap-4">
                <h2 id={previewTitleId} className="font-semibold">
                  {t("aiStudio.previewTitle")}
                </h2>
                <button
                  ref={closePreviewRef}
                  type="button"
                  onClick={() => setPreviewOpen(false)}
                  aria-label={t("aiStudio.closePreview")}
                  className="rounded-lg p-2 text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                >
                  <X className="size-5" aria-hidden />
                </button>
              </div>
              <img
                src={result.src}
                alt={t("aiStudio.resultAlt")}
                className="max-h-[calc(100dvh-9rem)] min-h-0 w-full flex-1 object-contain"
              />
              <div className="flex justify-end">
                <Button asChild size="sm" variant="secondary">
                  <a href={result.src} download={`onlywheels-ai-${generation.id.slice(0, 8)}`}>
                    <Download aria-hidden /> {t("aiStudio.download")}
                  </a>
                </Button>
              </div>
            </div>
          </div>,
          document.body,
        )}
    </li>
  );
}
