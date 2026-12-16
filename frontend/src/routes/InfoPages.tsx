import { Clock, Mail, MapPin, Phone, X } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router";

import { NotFoundPage } from "@/routes/ErrorPages";

const LEGAL_DOCS = ["terms", "privacy", "cookies"] as const;
type LegalDoc = (typeof LEGAL_DOCS)[number];

interface Section {
  title: string;
  text: string;
}

function PageTitle({ eyebrow, title }: { eyebrow: string; title: string }) {
  return (
    <div>
      <p className="flex items-center gap-3 text-xs font-bold tracking-[0.2em] text-primary uppercase">
        {eyebrow}
        <span aria-hidden className="bg-brand-gradient h-px w-10" />
      </p>
      <h1 className="mt-3 text-5xl font-extrabold md:text-6xl">{title}</h1>
    </div>
  );
}

/** Placeholder legal texts – to be replaced with texts reviewed by a lawyer before launch. */
export function LegalPage() {
  const { t } = useTranslation();
  const { doc } = useParams();
  const [photoPreviewOpen, setPhotoPreviewOpen] = useState(false);
  const photoTriggerRef = useRef<HTMLButtonElement>(null);
  const photoCloseRef = useRef<HTMLButtonElement>(null);
  const photoPreviewTitleId = useId();

  useEffect(() => {
    if (!photoPreviewOpen) return;

    const previousOverflow = document.body.style.overflow;
    const photoTrigger = photoTriggerRef.current;
    document.body.style.overflow = "hidden";
    photoCloseRef.current?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setPhotoPreviewOpen(false);
      } else if (event.key === "Tab") {
        event.preventDefault();
        photoCloseRef.current?.focus();
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = previousOverflow;
      photoTrigger?.focus();
    };
  }, [photoPreviewOpen]);

  if (!LEGAL_DOCS.includes(doc as LegalDoc)) return <NotFoundPage />;

  const sections = t(`legal.${doc}.sections`, { returnObjects: true }) as Section[];

  return (
    <section className="container-page grid gap-10 py-12 lg:grid-cols-[1fr_260px]">
      <article className="flex max-w-3xl flex-col gap-8">
        <PageTitle eyebrow={t("footer.legal")} title={t(`legal.${doc}.title`)} />
        <p className="rounded-xl border border-amber/30 bg-amber/10 px-4 py-3 text-sm text-amber">
          {doc === "terms" ? t("legal.terms.draft") : t("legal.draft")}
        </p>
        {sections.map((section) => (
          <div key={section.title}>
            <h2 className="text-lg font-bold">{section.title}</h2>
            <p className="mt-2 leading-relaxed text-muted-foreground">{section.text}</p>
          </div>
        ))}
        <p className="text-xs text-muted-foreground">{t("legal.updated")}</p>
      </article>
      <aside className="flex flex-col gap-4 self-start lg:sticky lg:top-28">
        <nav aria-label={t("footer.legal")} className="flex flex-col gap-2 rounded-2xl border border-white/[0.08] bg-card p-5">
          {LEGAL_DOCS.map((name) => (
            <Link
              key={name}
              to={`/legal/${name}`}
              aria-current={name === doc ? "page" : undefined}
              className="rounded-lg px-3 py-2 text-sm text-muted-foreground hover:bg-white/5 hover:text-foreground aria-[current=page]:bg-primary/15 aria-[current=page]:text-foreground"
            >
              {t(`legal.${name}.title`)}
            </Link>
          ))}
          <Link
            to="/contact"
            className="rounded-lg px-3 py-2 text-sm text-muted-foreground hover:bg-white/5 hover:text-foreground"
          >
            {t("footer.contact")}
          </Link>
        </nav>
        <button
          ref={photoTriggerRef}
          type="button"
          aria-label={t("aiStudio.previewTitle")}
          aria-haspopup="dialog"
          onClick={() => setPhotoPreviewOpen(true)}
          className="group w-full max-w-[260px] overflow-hidden rounded-2xl border border-white/[0.08] bg-card focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
        >
          <img
            src="/legal-wheel-photo.webp"
            alt="Beautiful Wheels In Your Area"
            loading="lazy"
            decoding="async"
            className="block h-auto w-full transition-transform duration-300 group-hover:scale-[1.02]"
          />
        </button>
      </aside>
      {photoPreviewOpen &&
        createPortal(
          <div
            className="fixed inset-0 z-[100] flex items-center justify-center bg-black/90 p-4 backdrop-blur-sm"
            onMouseDown={(event) => {
              if (event.target === event.currentTarget) setPhotoPreviewOpen(false);
            }}
          >
            <div
              role="dialog"
              aria-modal="true"
              aria-labelledby={photoPreviewTitleId}
              tabIndex={-1}
              className="flex max-h-[calc(100dvh-2rem)] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-white/10 bg-card p-3 shadow-2xl sm:p-4"
            >
              <div className="mb-3 flex items-center justify-between gap-4">
                <h2 id={photoPreviewTitleId} className="text-sm font-semibold">
                  {t("aiStudio.previewTitle")}
                </h2>
                <button
                  ref={photoCloseRef}
                  type="button"
                  onClick={() => setPhotoPreviewOpen(false)}
                  aria-label={t("aiStudio.closePreview")}
                  className="rounded-lg p-2 text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                >
                  <X className="size-5" aria-hidden />
                </button>
              </div>
              <img
                src="/legal-wheel-photo-preview.webp"
                alt="Beautiful Wheels In Your Area"
                className="max-h-[calc(100dvh-6rem)] w-full rounded-lg object-contain"
              />
            </div>
          </div>,
          document.body,
        )}
    </section>
  );
}

export function ContactPage() {
  const { t } = useTranslation();
  const items = [
    { icon: Mail, label: t("contact.email"), value: "contact@onlywheels.ro", href: "mailto:contact@onlywheels.ro" },
    { icon: Phone, label: t("contact.phone"), value: "+40 700 000 000", href: "tel:+40700000000" },
    { icon: MapPin, label: t("contact.address"), value: t("contact.addressValue") },
    { icon: Clock, label: t("contact.hours"), value: t("contact.hoursValue") },
  ];

  return (
    <section className="container-page flex flex-col gap-10 py-12">
      <PageTitle eyebrow={t("footer.help")} title={t("footer.contact")} />
      <p className="max-w-2xl text-muted-foreground">{t("contact.intro")}</p>
      <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {items.map(({ icon: Icon, label, value, href }) => (
          <li key={label} className="flex flex-col gap-3 rounded-2xl border border-white/[0.08] bg-card p-5">
            <span className="grid size-11 place-items-center rounded-xl bg-primary/15 text-primary">
              <Icon className="size-5" aria-hidden />
            </span>
            <span className="text-xs font-bold tracking-[0.15em] text-muted-foreground uppercase">{label}</span>
            {href ? (
              <a href={href} className="font-semibold hover:text-primary">
                {value}
              </a>
            ) : (
              <span className="font-semibold">{value}</span>
            )}
          </li>
        ))}
      </ul>
      <div className="rounded-2xl border border-white/[0.08] bg-card p-6 text-sm text-muted-foreground">
        <p>{t("contact.company")}</p>
        <p className="mt-2">
          {t("contact.anpc")}{" "}
          <a href="https://anpc.ro/ce-este-sal/" target="_blank" rel="noopener noreferrer" className="text-primary hover:underline">
            ANPC – SAL
          </a>
        </p>
      </div>
    </section>
  );
}
