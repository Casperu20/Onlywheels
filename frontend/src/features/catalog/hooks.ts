import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { catalogApi, type ProductType } from "./api";

export const catalogKeys = {
  products: (params: Record<string, string>) => ["catalog", "products", params] as const,
  product: (slug: string, vehicle?: string, showroom = false) =>
    ["catalog", "product", slug, vehicle ?? null, showroom] as const,
  brands: (type?: ProductType) => ["catalog", "brands", type ?? null] as const,
};

export function useProducts(params: Record<string, string>) {
  return useQuery({
    queryKey: catalogKeys.products(params),
    queryFn: () => catalogApi.products(params),
    placeholderData: keepPreviousData,
  });
}

export function useProduct(slug: string, vehicle?: string, showroom = false) {
  return useQuery({
    queryKey: catalogKeys.product(slug, vehicle, showroom),
    queryFn: () => catalogApi.product(slug, vehicle, showroom),
  });
}

export function useBrands(type?: ProductType) {
  return useQuery({
    queryKey: catalogKeys.brands(type),
    queryFn: () => catalogApi.brands(type),
    staleTime: 30 * 60_000,
  });
}
