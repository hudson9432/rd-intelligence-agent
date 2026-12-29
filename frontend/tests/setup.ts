import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

export const routerPush = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: routerPush }) }));

afterEach(() => {
  cleanup();
  routerPush.mockClear();
});
