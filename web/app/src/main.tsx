import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { ApiError } from "./api/port";
import { ApiProvider } from "./app/api-context";
import { makeRouter } from "./app/router";
import { selectApi } from "./app/select-api";
import { LiveProvider } from "./live/LiveProvider";
import { PromptHostProvider } from "./live/prompt-host";
import "./styles/theme.css";

const api = selectApi();
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Live events keep cached data current, so screens do not poll; a refused request
      // (4xx) is not retried, because retrying cannot change the answer.
      staleTime: 30_000,
      retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2,
    },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ApiProvider api={api}>
      <QueryClientProvider client={queryClient}>
        <LiveProvider api={api}>
          <PromptHostProvider><RouterProvider router={makeRouter()} /></PromptHostProvider>
        </LiveProvider>
      </QueryClientProvider>
    </ApiProvider>
  </StrictMode>,
);
