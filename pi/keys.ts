// Key names as the keyboard in use prints them. Pi does the same for its own hints (keybinding-hints.js).
export const keyLabel = (key: string, platform: string = process.platform): string => (platform === "darwin" ? key.replace(/\balt\b/gi, "option") : key);
