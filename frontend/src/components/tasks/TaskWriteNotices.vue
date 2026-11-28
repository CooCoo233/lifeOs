<script setup lang="ts">
import WriteRecoveryNotice from '@/components/common/WriteRecoveryNotice.vue'
import { useTasksStore } from '@/stores'

const store = useTasksStore()
</script>

<template>
  <WriteRecoveryNotice v-if="store.writeRecovery" v-bind="store.writeRecovery" :busy="store.writing"
    @retry="store.retryWriteRecovery" @acknowledge="store.acknowledgeWriteRecovery" />
  <WriteRecoveryNotice v-if="store.createRecovery" v-bind="store.createRecovery" :busy="store.writing"
    @retry="store.retryCreateRecovery" @acknowledge="store.acknowledgeExpiredCreate" />
</template>
