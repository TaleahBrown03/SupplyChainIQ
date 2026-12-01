/** Badge color for a purchase recommendation's action text. */
export function actionVariant(action: string) {
  if (action.startsWith("No bid")) return "critical" as const;
  if (action.startsWith("Send out") || action.startsWith("Award to faster")) return "warning" as const;
  if (action.startsWith("Award")) return "ok" as const;
  return "done" as const;
}
