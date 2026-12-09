type Result = {
  success: boolean;
  data: Array<any>;
};

/** 治理平台使用静态路由（home.ts），无动态路由需求 */
export const getAsyncRoutes = (): Promise<Result> => {
  return Promise.resolve({ success: true, data: [] });
};
