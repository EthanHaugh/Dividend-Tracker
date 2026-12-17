export function formatCurrency(value: number, currency: string): string {
  return new Intl.NumberFormat(undefined, {
    style: "currency",
    currency,
    currencyDisplay: "symbol",
  }).format(value);
}

export function getCurrencySymbol(currency: string): string {
  const currencyPart = new Intl.NumberFormat(undefined, {
    style: "currency",
    currency,
    currencyDisplay: "symbol",
  })
    .formatToParts(0)
    .find((part) => part.type === "currency");

  if (!currencyPart) {
    throw new Error(`Unable to determine symbol for currency: ${currency}`);
  }

  return currencyPart.value;
}
