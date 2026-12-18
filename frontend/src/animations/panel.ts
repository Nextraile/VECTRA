// Page-phase transitions: the leaving panel clears out before the next one
// comes in, so the two never overlap. The orb lives outside the animated
// content wrapper and keeps gliding between layouts on its own.
export const panelVariants = {
  initial: {},
  animate: {},
  exit: { transition: { duration: 0.35 } },
};

export const contentVariants = {
  initial: { opacity: 0, y: 20 },
  animate: {
    opacity: 1,
    y: 0,
    transition: {
      duration: 0.7,
      ease: [0.22, 1, 0.36, 1] as const,
      delay: 0.35,
    },
  },
  exit: {
    opacity: 0,
    y: -15,
    transition: { duration: 0.35, ease: "easeIn" as const },
  },
};
