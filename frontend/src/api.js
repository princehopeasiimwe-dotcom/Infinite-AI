import axios from "axios";
const api=axios.create({baseURL:import.meta.env.VITE_API_URL||"http://127.0.0.1:8000/api"});
api.interceptors.request.use(c=>{const t=localStorage.getItem("access");if(t)c.headers.Authorization=`Bearer ${t}`;return c;});
api.interceptors.response.use(r=>r,async e=>{const o=e.config;if(e.response?.status===401&&!o._retry&&localStorage.getItem("refresh")){o._retry=true;try{const {data}=await axios.post(`${api.defaults.baseURL}/auth/token/refresh/`,{refresh:localStorage.getItem("refresh")});localStorage.setItem("access",data.access);o.headers.Authorization=`Bearer ${data.access}`;return api(o);}catch{localStorage.clear();location.href="/login";}}return Promise.reject(e);});
export default api;
