/** The strain and stress components in Voigt's order; the service counts them from 1. */
export const VOIGT = ["xx", "yy", "zz", "yz", "xz", "xy"] as const;

/** A strain as a percentage, with a minus sign. */
export const strainText = (strain: number) => `${Number((strain * 100).toFixed(3))}%`.replace("-", "−");
