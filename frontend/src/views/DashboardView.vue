<script setup lang="ts">
import { mockHabits, mockPlans, mockTasks } from '@/data/mock'
import WelcomeBanner from '@/components/dashboard/WelcomeBanner.vue'
import HabitSummary from '@/components/dashboard/HabitSummary.vue'
import PlanSummary from '@/components/dashboard/PlanSummary.vue'
import TaskSummary from '@/components/dashboard/TaskSummary.vue'
</script>

<template>
  <div class="dashboard">
    <WelcomeBanner user-name="朋友" />
    <div class="dashboard__grid">
      <HabitSummary :habits="mockHabits" />
      <PlanSummary :plans="mockPlans" />
      <TaskSummary :tasks="mockTasks" />
    </div>
  </div>
</template>

<style scoped>
.dashboard {
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
  max-width: 1120px;
  margin: 0 auto;
}

.dashboard__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

@media (max-width: 900px) {
  .dashboard__grid {
    grid-template-columns: minmax(0, 1fr);
    gap: 10px;
  }
}
</style>