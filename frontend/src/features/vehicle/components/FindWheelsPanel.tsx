import { Grid3x3, Save } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";

import { getErrorMessage } from "@/api/errors";
import { Button } from "@/components/ui/button";
import { NativeSelect } from "@/components/ui/native-select";
import { useMe } from "@/features/auth";

import { vehicleLabel } from "../format";
import { useAddMyVehicle, useMyVehicles } from "../hooks";
import { useVehicleStore } from "../store";
import { VehicleSelector } from "./VehicleSelector";

/** Home page block: pick a car, then jump to the catalog filtered for it. */
export function FindWheelsPanel() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { data: user } = useMe();
  const setActive = useVehicleStore((s) => s.setActive);
  const active = useVehicleStore((s) => s.active);
  const vehicles = useMyVehicles(Boolean(user));
  const addVehicle = useAddMyVehicle();
  const activeGarageVehicle = vehicles.data?.find((vehicle) => vehicle.generation.id === active?.id);
  const activeLabel = activeGarageVehicle
    ? activeGarageVehicle.nickname || vehicleLabel(activeGarageVehicle.generation, t("vehicle.present"))
    : active?.label;

  return (
    <div
      id="vehicle-search"
      className="relative mt-8 rounded-3xl bg-linear-to-r from-electric/70 via-blue-400/25 to-electric/55 p-px shadow-[0_30px_80px_-40px_rgb(56_160_255/0.45)]"
    >
      <div className="min-w-0 overflow-hidden rounded-[calc(1.5rem-1px)] bg-[#10161c]/95 p-5 backdrop-blur sm:p-6 md:p-7">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <h2 className="heading-display text-2xl md:text-3xl">{t("vehicle.panelTitle")}</h2>
          <Link to="/account/garage" className="text-xs font-semibold text-electric hover:underline">
            {t("nav.garage")} →
          </Link>
        </div>
        <VehicleSelector
          submitLabel={t("vehicle.findWheels")}
          submitIcon={<Grid3x3 aria-hidden />}
          submitVariant="secondary"
          submitClassName="bg-electric text-[#07131a] shadow-[0_10px_30px_-12px_rgb(56_214_255/0.5)] hover:bg-electric/90 hover:shadow-[0_14px_36px_-10px_rgb(56_160_255/0.6)]"
          onSelect={(generation) => {
            setActive({ id: generation.id, label: vehicleLabel(generation, t("vehicle.present")) });
            navigate(`/catalog?type=wheel&vehicle=${generation.id}`);
          }}
          extraActions={(generation) =>
            user && generation ? (
              <Button
                type="button"
                variant="secondary"
                disabled={addVehicle.isPending}
                onClick={() =>
                  addVehicle.mutate(
                    { generation_id: generation.id },
                    {
                      onSuccess: () => toast.success(t("garage.saved")),
                      onError: (error) => toast.error(getErrorMessage(error, t("auth.genericError"))),
                    },
                  )
                }
              >
                <Save aria-hidden /> {t("garage.save")}
              </Button>
            ) : null
          }
        />
        <div className="mt-3 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
          {active ? (
            <>
              <span>{t("vehicle.activeLabel")}</span>
              <button
                type="button"
                onClick={() => navigate(`/catalog?type=wheel&vehicle=${active.id}`)}
                className="font-medium text-electric underline-offset-4 hover:underline"
              >
                {activeLabel}
              </button>
            </>
          ) : (
            <span>{t("vehicle.demoHint")}</span>
          )}
          {vehicles.data && vehicles.data.length > 1 && (
            <NativeSelect
              aria-label={t("vehicle.selectSavedCar")}
              value={activeGarageVehicle?.generation.id ?? ""}
              onChange={(event) => {
                const vehicle = vehicles.data?.find((item) => item.generation.id === event.target.value);
                if (vehicle) {
                  setActive({
                    id: vehicle.generation.id,
                    label: vehicle.nickname || vehicleLabel(vehicle.generation, t("vehicle.present")),
                  });
                }
              }}
              className="min-h-8 w-auto max-w-full py-1 text-xs"
            >
              <option value="" disabled>
                {t("vehicle.selectSavedCar")}
              </option>
              {vehicles.data.map((vehicle) => (
                <option key={vehicle.id} value={vehicle.generation.id}>
                  {vehicle.nickname || vehicleLabel(vehicle.generation, t("vehicle.present"))}
                </option>
              ))}
            </NativeSelect>
          )}
        </div>
      </div>
    </div>
  );
}
