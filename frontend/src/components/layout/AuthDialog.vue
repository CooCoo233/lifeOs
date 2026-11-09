<script setup lang="ts">
import { Button, Checkbox, Input } from 'ant-design-vue'
import { ref, watch } from 'vue'
import BaseModal from '@/components/common/BaseModal.vue'
import { useAuthStore } from '@/stores/auth'
import { requestRegistration } from '@/utils/authApi'

const open = defineModel<boolean>('open', { required: true })
const auth = useAuthStore()
const isRegister = ref(false)
const username = ref('')
const password = ref('')
const confirmPassword = ref('')
const autoLogin = ref(false)
const rememberPassword = ref(false)
const pending = ref(false)
const error = ref('')
const notice = ref('')

function switchMode(register: boolean): void {
  isRegister.value = register
  password.value = ''
  confirmPassword.value = ''
  error.value = ''
  notice.value = ''
}

watch(open, (visible) => {
  if (visible) return
  switchMode(false)
  username.value = ''
  autoLogin.value = false
  rememberPassword.value = false
})

async function saveBrowserCredential(account: string, secret: string): Promise<void> {
  const { PasswordCredential } = window as Window & {
    PasswordCredential?: new (data: { id: string; password: string }) => Credential
  }
  if (!PasswordCredential || !navigator.credentials) return
  try {
    await navigator.credentials.store(new PasswordCredential({ id: account, password: secret }))
  } catch {
    // 浏览器可能拒绝保存凭据，登录结果不受影响。
  }
}

async function submit(event: SubmitEvent): Promise<void> {
  if (pending.value) return
  // 读取实际输入值，兼容没有派发输入事件的浏览器自动填充。
  const fields = new FormData(event.currentTarget as HTMLFormElement)
  const account = String(fields.get('username') ?? '').trim()
  const secret = String(fields.get('password') ?? '')
  const confirmation = String(fields.get('confirm_password') ?? '')
  error.value = ''
  notice.value = ''
  if (!account || !secret) {
    error.value = '请输入账号和密码'
    return
  }
  if (isRegister.value && secret !== confirmation) {
    error.value = '两次输入的密码不一致'
    return
  }

  pending.value = true
  try {
    if (isRegister.value) {
      await requestRegistration(account, secret, confirmation)
      username.value = account
      switchMode(false)
      notice.value = '注册成功，请登录。'
    } else {
      await auth.login(account, secret, autoLogin.value)
      if (rememberPassword.value) void saveBrowserCredential(account, secret)
      open.value = false
    }
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '操作失败，请稍后重试'
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <BaseModal
    v-model:open="open"
    :title="isRegister ? '注册 LifeOS' : '登录 LifeOS'"
    :width="400"
    :closable="!pending"
    :keyboard="!pending"
    :mask-closable="false"
  >
    <form class="auth-form" :aria-busy="pending" @submit.prevent="submit" @input="error = ''">
      <label class="auth-form__field">
        <span>账号</span>
        <Input v-model:value="username" name="username" autocomplete="username" :maxlength="50" :disabled="pending" required />
      </label>
      <label class="auth-form__field">
        <span>密码</span>
        <Input
          :key="isRegister ? 'new-password' : 'current-password'"
          v-model:value="password"
          name="password"
          type="password"
          :autocomplete="isRegister ? 'new-password' : 'current-password'"
          :disabled="pending"
          required
        />
      </label>
      <label v-if="isRegister" class="auth-form__field">
        <span>确认密码</span>
        <Input v-model:value="confirmPassword" name="confirm_password" type="password" autocomplete="new-password" :disabled="pending" required />
      </label>
      <div v-else class="auth-form__options">
        <Checkbox v-model:checked="autoLogin" :disabled="pending">自动登录</Checkbox>
        <Checkbox v-model:checked="rememberPassword" :disabled="pending" :aria-describedby="rememberPassword ? 'auth-password-hint' : undefined">记住密码</Checkbox>
        <p v-if="rememberPassword" id="auth-password-hint" class="auth-form__hint">由浏览器密码管理器保存。</p>
      </div>
      <p v-if="error" class="auth-form__error" role="alert">{{ error }}</p>
      <p v-else-if="notice" class="auth-form__notice" role="status">{{ notice }}</p>
      <Button type="primary" html-type="submit" :loading="pending" block>{{ isRegister ? '注册' : '登录' }}</Button>
      <div class="auth-form__switch">
        {{ isRegister ? '已有账号？' : '还没有账号？' }}
        <Button type="link" html-type="button" :disabled="pending" @click="switchMode(!isRegister)">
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
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2) var(--space-3);
}

.auth-form__options :deep(.ant-checkbox-wrapper) {
  margin-inline-start: 0;
}

.auth-form__hint {
  width: 100%;
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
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
