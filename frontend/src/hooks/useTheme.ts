import { useState } from "react";
import type { MouseEvent } from "react";

import type { Theme } from "@/types/debug";

interface UseThemeOptions {
  initialTheme?: Theme;
}

export function useTheme({
  initialTheme,
}: UseThemeOptions = {}) {
  const [theme, setTheme] = useState<Theme>(() => {
    if (initialTheme) return initialTheme;

    if (typeof window === "undefined") return "light";

    return localStorage.getItem("theme") === "dark"
      ? "dark"
      : "light";
  });

  const [origin, setOrigin] = useState({
    x: 0,
    y: 0,
  });

  function toggleTheme(event: MouseEvent<HTMLButtonElement>) {
    const rect = event.currentTarget.getBoundingClientRect();

    setOrigin({
      x: rect.left + rect.width / 2,
      y: rect.top + rect.height / 2,
    });

    setTheme((current) =>
      current === "light" ? "dark" : "light"
    );
  }

  function applyTheme(nextTheme: Theme) {
    document.documentElement.dataset.theme = nextTheme;
    document.documentElement.style.colorScheme = nextTheme;

    localStorage.setItem("theme", nextTheme);
  }

  return {
    theme,
    origin,
    toggleTheme,
    applyTheme,
  };
}
