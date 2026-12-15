
import { Moon, Sun } from "lucide-react";

import "@/styles/theme-debug.css";
import { ThemeTransition } from "@/animations/transition";
import { useTheme } from "@/hooks/useTheme";

export default function ThemeDebug() {
  const {
    theme,
    origin,
    toggleTheme,
    applyTheme,
  } = useTheme();

  return (
    <div className="theme-debug">
      <div className="theme-debug-header">
        <div>
          <span className="theme-debug-eyebrow">
            APPEARANCE
          </span>

          <h4>Color Theme</h4>
        </div>

        <span className="theme-debug-status">
          {theme.toUpperCase()}
        </span>
      </div>

      <div className="theme-debug-options">
        <ThemeTransition
          theme={theme}
          origin={origin}
          duration={1}
          onSwitch={() => applyTheme(theme)}
        />

        <button
          type="button"
          className={theme === "light" ? "active" : ""}
          onClick={toggleTheme}
          aria-pressed={theme === "light"}
        >
          <Sun size={18} />
          <span>Light</span>
        </button>

        <button
          type="button"
          className={theme === "dark" ? "active" : ""}
          onClick={toggleTheme}
          aria-pressed={theme === "dark"}
        >
          <Moon size={18} />
          <span>Dark</span>
        </button>
      </div>

      <div className="theme-debug-description">
        <span>Current theme</span>
        <strong>
          {theme === "light" ? "Light mode" : "Dark mode"}
        </strong>
      </div>
    </div>
  );
}
