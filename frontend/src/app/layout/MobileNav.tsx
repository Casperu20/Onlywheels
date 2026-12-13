import { useTranslation } from "react-i18next";
import { NavLink } from "react-router";

import { cn } from "@/lib/utils";

import { mobileNav } from "./navigation";

export function MobileNav() {
  const { t } = useTranslation();
  return (
    <nav
      aria-label={t("nav.mobile")}
      className="fixed inset-x-0 bottom-0 z-50 grid grid-cols-5 border-t border-white/[0.08] bg-background pb-[env(safe-area-inset-bottom,0px)] shadow-[0_-8px_24px_rgb(0_0_0/0.4)] lg:hidden"
    >
      {mobileNav.map(({ to, labelKey, icon: Icon }) => (
        <NavLink
          key={to}
          to={to}
          end={to === "/"}
          className={({ isActive }) =>
            cn(
              "flex min-w-0 flex-col items-center gap-1 py-2.5 text-[10px] text-muted-foreground",
              isActive && "text-primary",
            )
          }
        >
          <Icon className="size-5" aria-hidden />
          <span className="max-w-full truncate">{t(labelKey)}</span>
        </NavLink>
      ))}
    </nav>
  );
}
