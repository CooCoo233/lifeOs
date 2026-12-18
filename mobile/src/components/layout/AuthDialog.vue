<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { requestRegistration } from '@/utils/authApi'
import { useFormFieldFeedback } from '@/composables/useFormFieldFeedback'

const props = defineProps<{ isRegister: boolean }>()
const emit = defineEmits<{ switchMode: [register: boolean] }>()
const auth = useAuthStore()
const username = ref('')
const nickname = ref('')
const password = ref('')
const confirmPassword = ref('')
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

function switchMode(): void {
  notice.value = ''
  emit('switchMode', !props.isRegister)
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
      // 与原「自动登录」未勾选时一致：不延长会话恢复。
      await auth.login(account, secret, false)
    }
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '操作失败，请稍后重试'
  } finally {
    isSubmitting.value = false
  }
}
</script>

<template>
  <form class="auth-form" novalidate :aria-busy="isSubmitting" @submit.prevent="submit" @input="error = ''">
    <label class="auth-field">
      <span>账号</span>
      <input :id="id('username')" :value="username" name="username" autocomplete="username" maxlength="50"
        :disabled="isSubmitting" required :class="{ 'is-error': errors.username }"
        :aria-invalid="Boolean(errors.username)" :aria-describedby="errors.username ? errorId : undefined"
        @input="username = ($event.target as HTMLInputElement).value; username.trim() && feedback.clear('username')" />
    </label>
    <label v-if="isRegister" class="auth-field">
      <span>昵称</span>
      <input :id="id('nickname')" :value="nickname" name="nickname" autocomplete="nickname" maxlength="30"
        :disabled="isSubmitting" required :class="{ 'is-error': errors.nickname }"
        :aria-invalid="Boolean(errors.nickname)" :aria-describedby="errors.nickname ? errorId : undefined"
        @input="nickname = ($event.target as HTMLInputElement).value; nickname.trim() && feedback.clear('nickname')" />
    </label>
    <div class="auth-field">
      <label :for="id('password')">密码</label>
      <div class="auth-password" :class="{ 'is-error': errors.password }">
        <input
          :key="isRegister ? 'new-password' : 'current-password'"
          :id="id('password')" :value="password" name="password"
          :type="passwordVisible ? 'text' : 'password'"
          :autocomplete="isRegister ? 'new-password' : 'current-password'"
          :disabled="isSubmitting" required
          :aria-invalid="Boolean(errors.password)"
          :aria-describedby="errors.password ? errorId : undefined"
          @input="password = ($event.target as HTMLInputElement).value; password && [...password].length <= 1024 && feedback.clear('password'); password && password === confirmPassword && feedback.clear('confirmation')" />
        <button type="button" :disabled="isSubmitting"
          :aria-label="passwordVisible ? '隐藏密码' : '显示密码'"
          @click="passwordVisible = !passwordVisible">{{ passwordVisible ? '隐藏' : '显示' }}</button>
      </div>
    </div>
    <label v-if="isRegister" class="auth-field">
      <span>确认密码</span>
      <input :id="id('confirmation')" :value="confirmPassword" name="confirm_password" type="password"
        autocomplete="new-password" :disabled="isSubmitting" required :class="{ 'is-error': errors.confirmation }"
        :aria-invalid="Boolean(errors.confirmation)" :aria-describedby="errors.confirmation ? errorId : undefined"
        @input="confirmPassword = ($event.target as HTMLInputElement).value; confirmPassword && confirmPassword === password && feedback.clear('confirmation')" />
    </label>
    <div v-if="!isRegister" class="auth-forgot">
      <button type="button" :disabled="isSubmitting" @click="notice = '暂不支持自助找回密码，请联系管理员重置。'">忘记密码</button>
    </div>
    <div class="auth-feedback" :tabindex="shownError || notice ? 0 : undefined">
      <p v-if="shownError" :id="errorId" class="auth-error" role="alert">{{ shownError }}</p>
      <p v-else-if="notice" class="auth-notice" role="status">{{ notice }}</p>
    </div>
    <button class="auth-submit" type="submit" :aria-label="isRegister ? '注册' : '登录'" :disabled="isSubmitting">
      {{ isSubmitting ? '请稍候…' : isRegister ? '注册' : '登录' }}
    </button>
    <p class="auth-switch">
      {{ isRegister ? '已有账号？' : '还没有账号？' }}
      <button type="button" :disabled="isSubmitting" @click="switchMode">{{ isRegister ? '返回登录' : '去注册' }}</button>
    </p>
  </form>
</template>

<style scoped>
.auth-form { display: grid; gap: 16px; }
.auth-field { display: grid; gap: 8px; }
.auth-field > span, .auth-field > label { margin: 0 2px; color: var(--ink-2); font-size: 13px; font-weight: 600; }
.auth-field input {
  width: 100%; height: 52px; padding: 0 16px; box-sizing: border-box;
  font: inherit; font-size: 15.5px; color: var(--ink);
  background: var(--surface); border: 1.5px solid var(--line); border-radius: 16px; outline: none;
  transition: border-color .15s ease, box-shadow .15s ease, background .15s ease;
}
.auth-field input:focus { border-color: var(--primary); background: var(--card); box-shadow: 0 0 0 3px var(--primary-soft); }
.auth-field input.is-error { border-color: var(--red); }
.auth-password { display: flex; align-items: center; height: 52px; padding-right: 8px; box-sizing: border-box;
  background: var(--surface); border: 1.5px solid var(--line); border-radius: 16px;
  transition: border-color .15s ease, box-shadow .15s ease, background .15s ease; }
.auth-password:focus-within { border-color: var(--primary); background: var(--card); box-shadow: 0 0 0 3px var(--primary-soft); }
.auth-password.is-error { border-color: var(--red); }
.auth-password input { flex: 1; min-width: 0; height: 100%; padding: 0 4px 0 16px; border: 0; background: transparent; box-shadow: none; }
.auth-password input:focus { box-shadow: none; background: transparent; }
.auth-password button { flex: none; min-height: 36px; padding: 0 8px; border: 0; background: transparent;
  color: var(--primary-ink); font: inherit; font-size: 13px; font-weight: 600; cursor: pointer; }
.auth-forgot { display: flex; justify-content: flex-end; margin-top: -8px; }
.auth-forgot button { min-height: 32px; padding: 4px 2px; border: 0; background: transparent;
  color: var(--primary-ink); font: inherit; font-size: 13px; cursor: pointer; }
.auth-feedback { min-height: 20px; font-size: 13.5px; line-height: 1.45; overflow-wrap: anywhere; }
.auth-feedback p { margin: 0; }
.auth-error { color: var(--red); }
.auth-notice { color: var(--primary-ink); }
.auth-submit { width: 100%; min-height: 54px; border: 0; border-radius: 16px; background: var(--primary);
  color: var(--on-primary); font: inherit; font-size: 15.5px; font-weight: 700; cursor: pointer; }
.auth-submit:active { transform: scale(.99); }
.auth-submit:disabled { opacity: .5; cursor: default; }
.auth-switch { margin: 0; text-align: center; color: var(--ink-2); font-size: 14px; }
.auth-switch button { min-height: 36px; padding: 0 4px; border: 0; background: transparent;
  color: var(--blue); font: inherit; font-size: 14px; font-weight: 600; cursor: pointer; }
</style>
