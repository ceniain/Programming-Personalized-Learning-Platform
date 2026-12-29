<template>
  <div>
    <div class="head">
      <h2 class="page-title">在线 IDE</h2>
      <div class="controls">
        <el-select v-model="language" style="width: 140px" @change="onLanguageChange">
          <el-option label="Python" value="python" />
          <el-option label="C 语言" value="c" />
        </el-select>
        <el-button type="primary" :loading="running" @click="run">运行</el-button>
      </div>
    </div>

    <div ref="editorRef" class="editor" />

    <el-card class="output">
      <template #header>
        <div class="output-head">
          <b>运行结果</b>
          <el-tag v-if="result" :type="result.passed ? 'success' : 'danger'">
            {{ result.passed ? '通过' : '未通过' }}
          </el-tag>
        </div>
      </template>
      <pre v-if="result?.stdout" class="stdout">{{ result.stdout }}</pre>
      <pre v-if="result?.stderr" class="stderr">{{ result.stderr }}</pre>
      <div v-if="result?.coach_feedback" class="coach">{{ result.coach_feedback }}</div>
      <div v-if="!result" class="empty">点击“运行”执行代码</div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref } from 'vue'
import * as monaco from 'monaco-editor'
import editorWorker from 'monaco-editor/editor/editor.worker?worker'
import { ElMessage } from 'element-plus'
import { runCode } from '../../api/student'

;(self as any).MonacoEnvironment = {
  getWorker() {
    return new editorWorker()
  },
}

const TEMPLATES: Record<string, string> = {
  python: '# 在此编写 Python 代码\nprint("Hello, World!")\n',
  c: '#include <stdio.h>\n\nint main() {\n    printf("Hello, World!\\n");\n    return 0;\n}\n',
}

const language = ref<'python' | 'c'>('python')
const editorRef = ref<HTMLDivElement>()
const running = ref(false)
const result = ref<any>(null)
let editor: monaco.editor.IStandaloneCodeEditor | null = null

onMounted(() => {
  editor = monaco.editor.create(editorRef.value!, {
    value: TEMPLATES.python,
    language: 'python',
    theme: 'vs-dark',
    automaticLayout: true,
    minimap: { enabled: false },
    fontSize: 14,
  })
})

function onLanguageChange() {
  editor?.setValue(TEMPLATES[language.value])
  monaco.editor.setModelLanguage(editor!.getModel()!, language.value)
}

async function run() {
  const code = editor?.getValue() || ''
  if (!code.trim()) {
    ElMessage.warning('请先输入代码')
    return
  }
  running.value = true
  try {
    result.value = await runCode(language.value, code)
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    running.value = false
  }
}

onBeforeUnmount(() => {
  editor?.dispose()
})
</script>

<style scoped>
.page-title {
  margin-top: 0;
}
.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.controls {
  display: flex;
  gap: 8px;
}
.editor {
  height: 48vh;
  border-radius: 8px;
  overflow: hidden;
  margin-bottom: 12px;
}
.output {
  margin-top: 12px;
}
.output-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.stdout {
  color: #333;
  white-space: pre-wrap;
}
.stderr {
  color: #f56c6c;
  white-space: pre-wrap;
}
.coach {
  margin-top: 8px;
  padding: 10px;
  background: #fdf6ec;
  border-radius: 6px;
  white-space: pre-wrap;
  color: #b88230;
}
.empty {
  color: #bbb;
}
</style>
