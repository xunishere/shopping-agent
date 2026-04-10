<template>
  <div class="app-shell">
    <header class="hero">
      <p class="eyebrow">Shopping Agent Prototype</p>
      <h1>智能导购与知识检索</h1>
      <p class="subtitle">
        先用后端结构化 SSE 打通导购追问、知识检索和商品推荐，再逐步完善交互体验。
      </p>
    </header>

    <main class="content">
      <section class="panel">
        <h2>聊天面板</h2>
        <ChatPanel />
      </section>
    </main>
  </div>
</template>

<script setup>
import ChatPanel from "./components/ChatPanel.vue";
</script>

<style scoped>
.app-shell {
  min-height: 100vh;
  padding: 32px 20px 48px;
  background:
    radial-gradient(circle at top left, #f4efe2 0%, transparent 28%),
    radial-gradient(circle at top right, #d7e8e2 0%, transparent 26%),
    linear-gradient(180deg, #fbfaf6 0%, #eef2ea 100%);
  color: #1f2b24;
  font-family: "PingFang SC", "Noto Sans SC", "Microsoft YaHei", sans-serif;
}

.hero {
  max-width: 960px;
  margin: 0 auto 24px;
}

.eyebrow {
  margin: 0 0 10px;
  font-size: 12px;
  letter-spacing: 0.18em;
  text-transform: uppercase;
  color: #557564;
}

.hero h1 {
  margin: 0;
  font-size: clamp(32px, 4vw, 54px);
  line-height: 1.05;
}

.subtitle {
  max-width: 720px;
  margin: 14px 0 0;
  font-size: 16px;
  line-height: 1.7;
  color: #4d6258;
}

.content {
  max-width: 960px;
  margin: 0 auto;
}

.panel {
  border: 1px solid rgba(84, 110, 96, 0.16);
  border-radius: 24px;
  padding: 24px;
  background: rgba(255, 255, 255, 0.74);
  backdrop-filter: blur(10px);
  box-shadow: 0 20px 60px rgba(56, 77, 67, 0.08);
}

.panel h2 {
  margin: 0 0 12px;
  font-size: 20px;
}

</style>
