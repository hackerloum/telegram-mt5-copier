import axios from "axios";

export const api = axios.create({
  baseURL: "http://localhost:8765/api",
  timeout: 10_000,
});
