<script setup lang="ts">
import { Button, Checkbox, Input } from 'ant-design-vue'
import { ref, watch } from 'vue'
import BaseModal from '@/components/common/BaseModal.vue'
import { useAuthStore } from '@/stores/auth'
import { requestRegistration } from '@/utils/authApi'

const open = defineModel<boolean>('open', { required: true })
const props = defineProps<{ isRegister: boolean }>()
const emit = defineEmits<{ switchMode: [register: boolean] }>()
const auth = useAuthStore()
const username = ref('')
const nickname = ref('')
const password = ref('')
const confirmPassword = ref('')
const autoLogin = ref(false)
const rememberPassword = ref(false)
const passwordVisible = ref(false)
const isSubmitting = ref(false)
const error = ref('')
const notice = ref('')

function resetFields(): void {
  nickname.value = ''
  password.value = ''
  confirmPassword.value = ''
  passwordVisible.value = false
  error.value = ''
}

watch(() => props.isRegister, resetFields)
watch(open, (visible) => {
  if (visible) return
  resetFields()
  username.value = ''
  autoLogin.value = false
  rememberPassword.value = false
  notice.value = ''
})

function switchMode(): void {
  notice.value = ''
  emit('switchMode', !props.isRegister)
}

async function offerBrowserPassword(account: string, secret: string): Promise<void> {
  const { PasswordCredential } = window as Window & {
    PasswordCredential?: new (data: { id: string; password: string }) => Credential
  }
  if (!PasswordCredential || !navigator.credentials?.store) return
  try {
    await navigator.credentials.store(new PasswordCredential({ id: account, password: secret }))
  } catch {
    // 浏览器可以拒绝保存，登录本身不受影响。
  }
}

async function submit(event: SubmitEvent): Promise<void> {
  if (isSubmitting.value) return
  // 读取实际输入值，兼容没有派发输入事件的浏览器自动填充。
  const fields = new FormData(event.currentTarget as HTMLFormElement)
  const account = String(fields.get('username') ?? '').trim()
  const displayName = String(fields.get('nickname') ?? '').trim()
  const secret = String(fields.get('password') ?? '')
  const confirmation = String(fields.get('confirm_password') ?? '')
  error.value = ''
  notice.value = ''
  if (!account || !secret) {
    error.value = '请输入账号和密码'
    return
  }
  if (props.isRegister) {
    if (!displayName) {
      error.value = '请输入昵称'
      return
    }
    if (secret !== confirmation) {
      error.value = '两次输入的密码不一致'
      return
    }
  }

  isSubmitting.value = true
  try {
    if (props.isRegister) {
      await requestRegistration(account, displayName, secret, confirmation)
      username.value = account
      notice.value = '注册成功，请登录。'
      emit('switchMode', false)
    } else {
      const remember = rememberPassword.value
      if (await auth.login(account, secret, autoLogin.value)) {
        if (remember) void offerBrowserPassword(account, secret)
        open.value = false
      }
    }
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '操作失败，请稍后重试'
  } finally {
    isSubmitting.value = false
  }
}
</script>

<template>
  <BaseModal
    v-model:open="open"
    :title="isRegister ? '注册 LifeOS' : '登录 LifeOS'"
    :width="400"
    :closable="!isSubmitting"
    :keyboard="!isSubmitting"
    :mask-closable="false"
  >
    <form class="auth-form" :aria-busy="isSubmitting" @submit.prevent="submit" @input="error = ''">
      <label class="auth-form__field">
        <span>账号</span>
        <Input v-model:value="username" name="username" autocomplete="username" :maxlength="50" :disabled="isSubmitting" required />
      </label>
      <label v-if="isRegister" class="auth-form__field">
        <span>昵称</span>
        <Input v-model:value="nickname" name="nickname" autocomplete="nickname" :maxlength="30" :disabled="isSubmitting" required />
      </label>
      <div class="auth-form__field">
        <label for="auth-password">密码</label>
        <Input
          :key="isRegister ? 'new-password' : 'current-password'"
          id="auth-password"
          v-model:value="password"
          name="password"
          :type="passwordVisible ? 'text' : 'password'"
          :autocomplete="isRegister ? 'new-password' : 'current-password'"
          :disabled="isSubmitting"
          required
        >
          <template #suffix>
            <button
              class="auth-form__visibility"
              type="button"
              :disabled="isSubmitting"
              :aria-label="passwordVisible ? '隐藏密码' : '显示密码'"
              @click="passwordVisible = !passwordVisible"
            >{{ passwordVisible ? '隐藏' : '显示' }}</button>
          </template>
        </Input>
      </div>
      <label v-if="isRegister" class="auth-form__field">
        <span>确认密码</span>
        <Input v-model:value="confirmPassword" name="confirm_password" type="password" autocomplete="new-password" :disabled="isSubmitting" required />
      </label>
      <div v-else class="auth-form__options">
        <div class="auth-form__choices">
          <Checkbox v-model:checked="autoLogin" :disabled="isSubmitting || !auth.supportsCookieSession" aria-describedby="auth-session-hint">自动登录</Checkbox>
          <Checkbox v-model:checked="rememberPassword" :disabled="isSubmitting" aria-describedby="auth-password-hint">记住密码</Checkbox>
        </div>
        <p id="auth-session-hint" class="auth-form__hint">{{ auth.supportsCookieSession
          ? '自动登录可恢复最多 30 天，连续 7 天未使用需重新登录。'
          : '当前浏览器仅支持本页登录，刷新后需重新登录。' }}</p>
        <p id="auth-password-hint" class="auth-form__hint">密码是否保存由浏览器密码管理器决定。</p>
      </div>
      <p v-if="error" class="auth-form__error" role="alert">{{ error }}</p>
      <p v-else-if="notice" class="auth-form__notice" role="status">{{ notice }}</p>
      <Button
        type="primary" html-type="submit" :aria-label="isRegister ? '注册' : '登录'"
        :loading="isSubmitting" :disabled="isSubmitting" block
      >{{ isRegister ? '注册' : '登录' }}</Button>
      <div class="auth-form__switch">
        {{ isRegister ? '已有账号？' : '还没有账号？' }}
        <Button type="link" html-type="button" :disabled="isSubmitting" @click="switchMode">
          {{ isRegister ? '返回登录' : '去注册' }}
        </Button>
      </div>
    </form>
  </BaseModal>
</template>

<style scoped>
.auth-form,
.auth-form__field {
  display: grid;
}

.auth-form {
  gap: var(--space-4);
}

.auth-form__field {
  gap: var(--space-1);
  color: var(--color-text-secondary);
}

.auth-form__options {
  display: grid;
  gap: var(--space-1);
}

.auth-form__choices {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2) var(--space-3);
}

.auth-form__choices :deep(.ant-checkbox-wrapper) {
  margin-inline-start: 0;
}

.auth-form__hint {
  margin: 0;
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.auth-form__visibility {
  min-height: 24px;
  padding-inline: var(--space-1);
  border: 0;
  border-radius: var(--radius-sm);
  color: var(--color-primary-deep);
  background: transparent;
  cursor: pointer;
}

.auth-form__visibility:focus-visible,
.auth-form__field :deep(.ant-input-affix-wrapper:has(input:focus-visible)) {
  outline: 2px solid var(--color-primary);
  outline-offset: 2px;
}

.auth-form__error {
  color: var(--color-danger-deep);
}

.auth-form__notice {
  color: var(--color-primary-deep);
}

.auth-form__switch {
  text-align: center;
  color: var(--color-text-secondary);
}

.auth-form__switch :deep(.ant-btn) {
  padding-inline: var(--space-1);
}
</style>
