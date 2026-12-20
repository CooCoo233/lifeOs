<script setup lang="ts">
import { Button, Checkbox, Input } from 'ant-design-vue'
import { computed, ref, watch } from 'vue'
import BaseModal from '@/components/common/BaseModal.vue'
import { useAuthStore } from '@/stores/auth'
import { requestRegistration } from '@/utils/authApi'
import { useFormFieldFeedback } from '@/composables/useFormFieldFeedback'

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
const feedback = useFormFieldFeedback<'username' | 'nickname' | 'password' | 'confirmation'>()
const { id, errors } = feedback
const errorId = id('username') + '-error'
const shownError = computed(() => [...new Set(Object.values(errors.value))].join(' ') || error.value)

function resetFields(): void {
  nickname.value = ''
  password.value = ''
  confirmPassword.value = ''
  passwordVisible.value = false
  error.value = ''
  feedback.reset()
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
  const missingCredentials = '请输入账号和密码'
  const next = {
    ...(!account && { username: missingCredentials }),
    ...(props.isRegister && !displayName && { nickname: '请输入昵称' }),
    ...(!secret ? { password: missingCredentials } : [...secret].length > 1024 ? { password: '密码最多 1024 个字符' } : {}),
    ...(props.isRegister && (!confirmation || secret !== confirmation) && { confirmation: confirmation
      ? '两次输入的密码不一致' : '请确认密码' }),
  }
  if (Object.keys(next).length) {
    feedback.show(next)
    return
  }

  feedback.reset()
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
    <form class="auth-form" novalidate :aria-busy="isSubmitting" @submit.prevent="submit" @input="error = ''">
      <label class="auth-form__field">
        <span>账号</span>
        <Input :id="id('username')" :value="username" name="username" autocomplete="username" :maxlength="50"
          :disabled="isSubmitting" required :status="errors.username ? 'error' : undefined"
          :aria-invalid="Boolean(errors.username)" :aria-describedby="errors.username ? errorId : undefined"
          @update:value="username = $event; $event.trim() && feedback.clear('username')" />
      </label>
      <label v-if="isRegister" class="auth-form__field">
        <span>昵称</span>
        <Input :id="id('nickname')" :value="nickname" name="nickname" autocomplete="nickname" :maxlength="30"
          :disabled="isSubmitting" required :status="errors.nickname ? 'error' : undefined"
          :aria-invalid="Boolean(errors.nickname)" :aria-describedby="errors.nickname ? errorId : undefined"
          @update:value="nickname = $event; $event.trim() && feedback.clear('nickname')" />
      </label>
      <div class="auth-form__field">
        <label :for="id('password')">密码</label>
        <Input
          :key="isRegister ? 'new-password' : 'current-password'"
          :id="id('password')"
          :value="password"
          name="password"
          :type="passwordVisible ? 'text' : 'password'"
          :autocomplete="isRegister ? 'new-password' : 'current-password'"
          :disabled="isSubmitting"
          required
          :status="errors.password ? 'error' : undefined"
          :aria-invalid="Boolean(errors.password)"
          :aria-describedby="errors.password ? errorId : undefined"
          @update:value="password = $event; $event && [...$event].length <= 1024 && feedback.clear('password'); $event && $event === confirmPassword && feedback.clear('confirmation')"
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
        <Input :id="id('confirmation')" :value="confirmPassword" name="confirm_password" type="password"
          autocomplete="new-password" :disabled="isSubmitting" required :status="errors.confirmation ? 'error' : undefined"
          :aria-invalid="Boolean(errors.confirmation)" :aria-describedby="errors.confirmation ? errorId : undefined"
          @update:value="confirmPassword = $event; $event && $event === password && feedback.clear('confirmation')" />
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
      <div class="auth-form__feedback" :tabindex="shownError || notice ? 0 : undefined">
        <p v-if="shownError" :id="errorId" class="auth-form__error" role="alert">{{ shownError }}</p>
        <p v-else-if="notice" class="auth-form__notice" role="status">{{ notice }}</p>
      </div>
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
  color: var(--color-text-help);
  font-size: 12px;
  line-height: 1.6;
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

.auth-form__feedback {
  block-size: 2.8em;
  font-size: var(--font-size-sm);
  line-height: 1.4;
  overflow-y: auto;
  overflow-wrap: anywhere;
}

.auth-form__feedback p { margin: 0; }

.auth-form__error {
  color: var(--color-danger-deep);
}

.auth-form__notice {
  color: var(--color-primary-deep);
}

.auth-form__switch {
  text-align: center;
  color: var(--color-text-help);
}

.auth-form__switch :deep(.ant-btn) {
  padding-inline: var(--space-1);
}

/* 组D对齐：登录弹窗圆角、输入与主按钮温暖圆润 */
.auth-form__field :deep(.ant-input), .auth-form__field :deep(.ant-input-affix-wrapper) {
  border-radius: 12px; min-height: 42px; }
.auth-form > .ant-btn-primary { min-height: 46px; border-radius: 14px;
  box-shadow: 0 8px 22px rgba(var(--color-primary-rgb), .24); }
.auth-form__error, .auth-form__notice { padding: 8px 12px; border-radius: 12px; }
.auth-form__error { background: var(--color-danger-soft, var(--color-surface-2)); }
.auth-form__notice { background: var(--color-primary-soft); }

</style>

<style>
/* 模拟器规格：登录弹窗圆角 20、serif 标题 */
.lifeos-modal .ant-modal-content { border-radius: 20px; overflow: hidden; }
.lifeos-modal .ant-modal-title { font-family: 'Noto Serif SC', 'Songti SC', SimSun, serif; letter-spacing: .02em; }
</style>
