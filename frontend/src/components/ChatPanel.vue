<template>
  <section class="chat-shell">
    <div class="chat-frame">
      <div class="chat-header">
        <div>
          <p class="chat-kicker">Agent Workspace</p>
          <h3>导购对话</h3>
        </div>
        <p class="session">
          Session: <code>{{ sessionId || "尚未建立" }}</code>
        </p>
      </div>

      <div class="message-viewport">
        <div v-if="renderedMessages.length === 0" class="empty-state">
          <p class="empty-title">从你的第一句话开始</p>
          <p class="empty-text">
            可以直接告诉我你想买什么，也可以只说一个大概方向，我会继续追问关键需求。
          </p>
          <div class="starter-list">
            <button
              type="button"
              class="starter"
              @click="applySuggestion('我想买一台笔记本，主要办公学习，预算6000以内')"
            >
              办公学习笔记本
            </button>
            <button
              type="button"
              class="starter"
              @click="applySuggestion('高性能是什么意思')"
            >
              知识解释问题
            </button>
            <button
              type="button"
              class="starter"
              @click="applySuggestion('我想买一部手机，比较看重拍照和续航')"
            >
              手机导购问题
            </button>
          </div>
        </div>

        <div v-else class="message-stack">
          <div
            v-for="(item, index) in renderedMessages"
            :key="`${item.kind}-${index}-${item.id || 'noid'}`"
            class="message-row"
            :class="`row-${item.kind}`"
          >
            <div class="message-card" :class="`kind-${item.kind}`">
              <template v-if="item.kind === 'user'">
                <p class="label">用户</p>
                <p class="text">{{ item.content }}</p>
              </template>

              <template v-else-if="item.kind === 'text'">
                <p class="label">Agent</p>
                <p class="text whitespace">{{ item.content }}</p>
              </template>

              <template v-else-if="item.kind === 'question'">
                <p class="label">追问</p>
                <p class="text">{{ item.question }}</p>
                <div v-if="item.options?.length" class="chips">
                  <button
                    v-for="option in item.options"
                    :key="option.value"
                    type="button"
                    class="chip"
                    @click="applySuggestion(option.value)"
                  >
                    {{ option.label }}
                  </button>
                </div>
              </template>

              <template v-else-if="item.kind === 'tool_status'">
                <p class="label">工具状态</p>
                <p class="text">
                  {{ item.toolName }} · {{ item.status }} · {{ item.message }}
                </p>
              </template>

              <template v-else-if="item.kind === 'product_list'">
                <p class="label">推荐结果</p>
                <p class="text">{{ item.summary }}</p>
                <div class="product-list">
                  <article
                    v-for="product in item.products"
                    :key="product.product_url"
                    class="product-card"
                  >
                    <p class="product-title">{{ product.title }}</p>
                    <p class="product-meta">{{ product.platform }} · ¥{{ product.price }}</p>
                    <p class="product-reason">{{ product.reason }}</p>
                    <p
                      v-if="product.matched_requirements?.length"
                      class="product-match"
                    >
                      匹配：{{ product.matched_requirements.join(" / ") }}
                    </p>
                    <a
                      class="product-link"
                      :href="product.product_url"
                      target="_blank"
                      rel="noreferrer"
                    >
                      查看商品
                    </a>
                  </article>
                </div>
              </template>

              <template v-else-if="item.kind === 'error'">
                <p class="label">错误</p>
                <p class="text">{{ item.errorMessage }}</p>
              </template>
            </div>
          </div>
        </div>
      </div>

      <form class="composer" @submit.prevent="handleSubmit">
        <div class="composer-inner">
          <textarea
            v-model="draft"
            class="input"
            rows="1"
            :disabled="isLoading"
            placeholder="输入你的需求，比如：我想买一台笔记本，主要办公学习，预算6000以内。"
          />
          <button
            type="submit"
            class="send"
            :disabled="isLoading || !draft.trim()"
          >
            {{ isLoading ? "发送中..." : "发送" }}
          </button>
        </div>
        <p class="hint">支持多轮追问、知识说明和结构化商品推荐。</p>
      </form>
    </div>
  </section>
</template>

<script setup>
import { ref } from "vue";
import { streamChat } from "../api/chat";

const draft = ref("");
const isLoading = ref(false);
const sessionId = ref("");
const renderedMessages = ref([]);

function applySuggestion(value) {
  const normalized = String(value || "").trim();
  if (!normalized) return;

  if (!draft.value.trim()) {
    draft.value = normalized;
    return;
  }

  const existingParts = draft.value
    .split(/[，,]/)
    .map((part) => part.trim())
    .filter(Boolean);

  if (existingParts.includes(normalized)) {
    return;
  }

  draft.value = `${draft.value.trim()}，${normalized}`;
}

function pushUserMessage(content) {
  renderedMessages.value.push({
    kind: "user",
    content,
  });
}

function pushEventMessage(parsedEvent) {
  const payload = parsedEvent?.data;
  if (!payload) return;

  if (parsedEvent.event === "start" && payload.session_id) {
    sessionId.value = payload.session_id;
    return;
  }

  if (parsedEvent.event === "text") {
    renderedMessages.value.push({
      kind: "text",
      id: parsedEvent.id,
      content: payload.content,
    });
    return;
  }

  if (parsedEvent.event === "question") {
    renderedMessages.value.push({
      kind: "question",
      id: parsedEvent.id,
      question: payload.question,
      options: payload.options || [],
    });
    return;
  }

  if (parsedEvent.event === "tool_status") {
    renderedMessages.value.push({
      kind: "tool_status",
      id: parsedEvent.id,
      toolName: payload.tool_name,
      status: payload.status,
      message: payload.message,
    });
    return;
  }

  if (parsedEvent.event === "product_list") {
    renderedMessages.value.push({
      kind: "product_list",
      id: parsedEvent.id,
      summary: payload.summary,
      products: payload.products || [],
    });
    return;
  }

  if (parsedEvent.event === "error") {
    renderedMessages.value.push({
      kind: "error",
      id: parsedEvent.id,
      errorMessage: payload.error_message || "未知错误",
    });
  }
}

async function handleSubmit() {
  const message = draft.value.trim();
  if (!message || isLoading.value) return;

  pushUserMessage(message);
  draft.value = "";
  isLoading.value = true;

  try {
    await streamChat({
      message,
      sessionId: sessionId.value || null,
      onEvent: pushEventMessage,
    });
  } catch (error) {
    renderedMessages.value.push({
      kind: "error",
      errorMessage: error instanceof Error ? error.message : "请求失败",
    });
  } finally {
    isLoading.value = false;
  }
}
</script>

<style scoped>
.chat-shell {
  display: flex;
  min-height: 72vh;
}

.chat-frame {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  width: 100%;
  min-height: 72vh;
  border-radius: 28px;
  overflow: hidden;
  background: rgba(255, 255, 255, 0.68);
  border: 1px solid rgba(84, 110, 96, 0.14);
  box-shadow: 0 24px 60px rgba(54, 78, 66, 0.1);
}

.chat-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  padding: 20px 22px 14px;
  border-bottom: 1px solid rgba(84, 110, 96, 0.1);
  background: rgba(250, 251, 248, 0.85);
}

.chat-kicker {
  margin: 0 0 6px;
  font-size: 11px;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  color: #5c7869;
}

.chat-header h3 {
  margin: 0;
  font-size: 24px;
  line-height: 1.15;
}

.session {
  margin: 2px 0 0;
  color: #60736a;
  font-size: 13px;
}

.message-viewport {
  min-height: 0;
  overflow: auto;
  padding: 20px;
  background:
    radial-gradient(circle at top right, rgba(215, 232, 226, 0.5) 0%, transparent 22%),
    linear-gradient(180deg, rgba(249, 250, 247, 0.96) 0%, rgba(242, 246, 241, 0.96) 100%);
}

.message-stack {
  display: grid;
  gap: 14px;
}

.empty-state {
  min-height: 100%;
  display: grid;
  place-content: center;
  text-align: center;
  gap: 12px;
}

.empty-title {
  margin: 0;
  font-size: 24px;
  font-weight: 700;
  color: #274536;
}

.empty-text {
  max-width: 460px;
  margin: 0;
  line-height: 1.8;
  color: #5d7368;
}

.starter-list {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  justify-content: center;
  margin-top: 8px;
}

.starter {
  border: 1px solid rgba(84, 110, 96, 0.14);
  border-radius: 999px;
  padding: 10px 14px;
  background: rgba(255, 255, 255, 0.9);
  color: #234232;
  cursor: pointer;
}

.message-row {
  display: flex;
}

.row-user {
  justify-content: flex-end;
}

.message-card {
  max-width: min(78%, 760px);
  border-radius: 20px;
  padding: 16px 18px;
  background: #ffffff;
  border: 1px solid rgba(88, 111, 99, 0.12);
  box-shadow: 0 10px 26px rgba(47, 68, 57, 0.06);
}

.kind-user {
  background: linear-gradient(180deg, #edf3e8 0%, #dfe9dd 100%);
}

.kind-question {
  background: #eef7f1;
}

.kind-tool_status {
  background: #f4f7fb;
}

.kind-product_list {
  background: #f8fbf8;
}

.kind-error {
  background: #fff2f0;
  border-color: rgba(191, 89, 66, 0.18);
}

.label {
  margin: 0 0 8px;
  font-size: 11px;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: #5e766a;
}

.text {
  margin: 0;
  line-height: 1.75;
  color: #1f2b24;
}

.whitespace {
  white-space: pre-wrap;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}

.chip {
  border: none;
  border-radius: 999px;
  padding: 8px 12px;
  background: #dceee2;
  color: #204333;
  cursor: pointer;
}

.product-list {
  display: grid;
  gap: 12px;
  margin-top: 14px;
}

.product-card {
  border-radius: 16px;
  padding: 14px;
  background: #ffffff;
  border: 1px solid rgba(84, 110, 96, 0.12);
}

.product-title,
.product-meta,
.product-reason,
.product-match {
  margin: 0 0 8px;
}

.product-title {
  font-weight: 700;
}

.product-meta,
.product-match {
  color: #557564;
  font-size: 14px;
}

.product-reason {
  line-height: 1.6;
}

.product-link {
  color: #255f44;
  font-weight: 600;
  text-decoration: none;
}

.composer {
  padding: 16px 18px 18px;
  border-top: 1px solid rgba(84, 110, 96, 0.1);
  background: rgba(250, 251, 248, 0.9);
}

.composer-inner {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 12px;
  align-items: end;
  border: 1px solid rgba(84, 110, 96, 0.14);
  border-radius: 22px;
  background: #ffffff;
  padding: 10px;
}

.input {
  width: 100%;
  min-height: 58px;
  max-height: 160px;
  resize: vertical;
  border: none;
  background: transparent;
  padding: 10px 12px;
  font: inherit;
  color: #1f2b24;
}

.input:focus {
  outline: none;
}

.send {
  border: none;
  border-radius: 999px;
  min-width: 104px;
  padding: 14px 18px;
  background: #244f3b;
  color: #ffffff;
  font: inherit;
  font-weight: 700;
  cursor: pointer;
}

.send:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.hint {
  margin: 10px 4px 0;
  color: #70837a;
  font-size: 13px;
}

@media (max-width: 720px) {
  .chat-header {
    flex-direction: column;
  }

  .message-card {
    max-width: 100%;
  }

  .composer-inner {
    grid-template-columns: 1fr;
  }
}
</style>
