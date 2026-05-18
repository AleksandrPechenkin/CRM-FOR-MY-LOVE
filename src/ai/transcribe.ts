/**
 * Transcribe a phone recording and produce a CRM comment via Cursor SDK.
 * Usage: npx tsx src/ai/transcribe.ts <path-to-audio>
 * Output: JSON line {"comment":"..."} on stdout
 */

import { readFileSync, existsSync } from "node:fs";
import { resolve, basename } from "node:path";
import { Agent, CursorAgentError } from "@cursor/sdk";

const EXAMPLE_COMMENT = `Не дозвонился. продать вторичку сначала. 2к в хрущевке. есть маткап. купить в новостройке. сейчас в больнице созвониться после праздников. смс отправила`;

function buildPrompt(audioPath: string, fileSizeKb: number): string {
  return `Ты помогаешь менеджеру по недвижимости в CRM OZ-pro.

Задача:
1. Расшифруй телефонный разговор из аудиофайла в рабочей папке проекта.
2. Напиши ОДИН комментарий для ленты CRM на русском языке.

Файл записи (относительно корня проекта): ${audioPath}
Размер файла: ~${fileSizeKb} KB

Стиль комментария — как у менеджера, короткие фразы через точку, без нумерации и буллетов.
Пример стиля:
«${EXAMPLE_COMMENT}»

Правила:
- Только факты из разговора: запрос клиента, возражения, договорённости, когда перезвонить.
- Не выдумывай то, чего не было в записи.
- Если аудио неразборчиво — напиши: «запись неразборчива, требует проверки менеджером».
- Ответь ТОЛЬКО текстом комментария, без пояснений и заголовков.`;
}

async function main(): Promise<void> {
  const audioArg = process.argv[2];
  if (!audioArg) {
    console.error("Usage: npx tsx src/ai/transcribe.ts <audio-file>");
    process.exit(1);
  }

  const apiKey = process.env.CURSOR_API_KEY?.trim();
  if (!apiKey) {
    console.error("CURSOR_API_KEY is not set");
    process.exit(1);
  }

  const projectRoot = resolve(process.cwd());
  const audioAbs = resolve(audioArg);
  if (!existsSync(audioAbs)) {
    console.error(`File not found: ${audioAbs}`);
    process.exit(1);
  }

  const stat = readFileSync(audioAbs);
  const sizeKb = Math.round(stat.length / 1024);
  const relPath = audioAbs.startsWith(projectRoot)
    ? audioAbs.slice(projectRoot.length + 1).replace(/\\/g, "/")
    : basename(audioAbs);

  const modelId = process.env.CURSOR_MODEL?.trim() || "composer-2";
  const prompt = buildPrompt(relPath, sizeKb);

  try {
    const result = await Agent.prompt(prompt, {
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
      console.error("Agent returned empty comment");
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
