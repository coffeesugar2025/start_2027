import {createRouter,createWebHistory} from 'vue-router'
import Dashboard from './views/Dashboard.vue'
import Chat from './views/Chat.vue'
import Employees from './views/Employees.vue'
import Attendance from './views/Attendance.vue'
import Agents from './views/Agents.vue'
import Knowledge from './views/Knowledge.vue'
import Approvals from './views/Approvals.vue'
const router=createRouter({history:createWebHistory(),routes:[
{path:'/',component:Dashboard},{path:'/chat',component:Chat},{path:'/employees',component:Employees},
{path:'/attendance',component:Attendance},{path:'/agents',component:Agents},{path:'/knowledge',component:Knowledge},{path:'/approvals',component:Approvals}
]})
export default router
