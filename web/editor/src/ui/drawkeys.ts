// Keys in the Draw tool, as in Avogadro's Draw tool: typing an element symbol sets the element
// that new atoms get, and 1, 2 and 3 set the bond order. A second letter typed within a second
// of the first makes a two-letter symbol when one exists ("C" then "l" gives Cl). The element
// symbols come from the service's vocabulary. The keys only choose what the next click draws;
// the click itself sends a command such as `add N, 1 0 0` to the service.

export const TWO_LETTER_WINDOW_MS = 1000;

export interface DrawSettings {
  readonly element: string;
  readonly bondOrder: number;
}

const symbol = (text: string) => text.slice(0, 1).toUpperCase() + text.slice(1).toLowerCase();

export class DrawKeys {
  private settings: DrawSettings = { element: "C", bondOrder: 1 };
  private lastLetter: { symbol: string; at: number } | null = null;

  constructor(
    private readonly elements: ReadonlySet<string>,
    private readonly now: () => number = () => Date.now(),
  ) {}

  get current(): DrawSettings {
    return this.settings;
  }

  /** Handles one key; returns true when the key changed a setting. */
  key(key: string): boolean {
    const time = this.now();
    if (key === "1" || key === "2" || key === "3") {
      this.settings = { ...this.settings, bondOrder: Number(key) };
      this.lastLetter = null;
      return true;
    }
    if (!/^[a-zA-Z]$/.test(key)) return false;
    if (this.lastLetter && time - this.lastLetter.at <= TWO_LETTER_WINDOW_MS) {
      const pair = symbol(this.lastLetter.symbol + key);
      if (this.elements.has(pair)) {
        this.settings = { ...this.settings, element: pair };
        this.lastLetter = null;
        return true;
      }
    }
    const single = symbol(key);
    this.lastLetter = { symbol: single, at: time };
    if (this.elements.has(single)) {
      this.settings = { ...this.settings, element: single };
      return true;
    }
    return false;
  }
}
