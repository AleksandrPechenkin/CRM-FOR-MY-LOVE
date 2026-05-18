/**
 * Краткий комментарий для CRM по тексту расшифровки (Cursor SDK).
 * Usage: npx tsx src/ai/summarize.ts <path-to-transcript.txt>
 */

import { readFileSync, existsSync } from "node:fs";
import { resolve } from "node:path";
import { Agent, CursorAgentError } from "@cursor/sdk";

const EXAMPLE =
  "Не дозвонился. продать вторичку сначала. 2к в хрущевке. есть маткап. купить в новостройке. сейчас в больнице созвониться после праздников. смс отправила";

function buildPrompt(transcript: string): string {
  return `Ты помощник менеджера по недвижимости в CRM OZ-pro.

Ниже — расшифровка телефонного разговора. Напиши ОДИН комментарий для ленты CRM на русском.

Стиль: короткие фразы через точку, как у менеджера. Без нумерации.
Пример стиля: «${EXAMPLE}»

Правила:
- Только факты из текста, не выдумывай.
- Если мало информации — так и напиши кратко.

Расшифровка:
---
${transcript.slice(0, 12000)}
---

Ответь ТОЛЬКО текстом комментария.`;
}

async function main(): Promise<void> {
  const fileArg = process.argv[2];
  if (!fileArg) {
    console.error("Usage: tsx src/ai/summarize.ts <transcript.txt>");
    process.exit(1);
  }

  const apiKey = process.env.CURSOR_API_KEY?.trim();
  if (!apiKey) {
    console.error("CURSOR_API_KEY is not set");
    process.exit(1);
  }

  const path = resolve(fileArg);
  if (!existsSync(path)) {
    console.error(`File not found: ${path}`);
    process.exit(1);
  }

  const transcript = readFileSync(path, "utf-8").trim();
  if (!transcript) {
    console.error("Transcript file is empty");
    process.exit(1);
  }

  const modelId = process.env.CURSOR_MODEL?.trim() || "composer-2";
  const projectRoot = resolve(process.cwd());

  try {
    const result = await Agent.prompt(buildPrompt(transcript), {
      apiKey,
      model: { id: modelId },
      local: { cwd: projectRoot, settingSources: [] },
    });

    if (result.status === "error") {
      console.error(`Agent run failed: ${result.id ?? "unknown"}`);
      process.exit(2);
    }

    const text = (result.result ?? "").trim();
    if (!text) {
      console.error("Empty comment from agent");
      process.exit(2);
    }

    console.log(JSON.stringify({ comment: text }));
  } catch (err) {
    if (err instanceof CursorAgentError) {
      console.error(`Cursor startup error: ${err.message} (retryable=${err.isRetryable})`);
      process.exit(1);
    }
    throw err;
  }
}

main();
