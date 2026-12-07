import axios from 'axios'
export const api=axios.create({baseURL:import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1',timeout:20000})
api.interceptors.request.use(config=>{config.headers['X-User-Id']='demo-hr';config.headers['X-Tenant-Id']='demo';config.headers['X-Roles']='hr,manager,hr_admin';return config})
