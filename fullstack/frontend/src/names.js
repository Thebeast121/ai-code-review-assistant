const NAMES = { claude: "Claude", openai: "OpenAI" };

export const providerName = (id) => NAMES[id] ?? id;
