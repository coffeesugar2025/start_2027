from app.agents.base import EmployeeAgent, RecruitmentAgent, AttendanceAgent, LearningAgent, PerformanceAgent, OnboardingAgent, AnalyticsAgent

class HRSupervisor:
    def __init__(self):
        self.agents={"employee":EmployeeAgent(),"recruitment":RecruitmentAgent(),"attendance":AttendanceAgent(),
                     "learning":LearningAgent(),"performance":PerformanceAgent(),"onboarding":OnboardingAgent(),"analytics":AnalyticsAgent()}
    def route(self,message: str) -> str:
        text=message.lower()
        if any(k in text for k in ["招聘","简历","候选人","岗位","面试","recruit","candidate","job description","jd"]): return "recruitment"
        if any(k in text for k in ["请假","年假","病假","考勤","假期","leave","attendance"]): return "attendance"
        if any(k in text for k in ["培训","课程","学习计划","learning","training"]): return "learning"
        if any(k in text for k in ["绩效","目标","晋升","performance","review"]): return "performance"
        if any(k in text for k in ["入职","新员工","onboarding"]): return "onboarding"
        if any(k in text for k in ["统计","分析","离职率","招聘周期","headcount","analytics"]): return "analytics"
        return "employee"
    def run(self,message,context=None):
        key=self.route(message)
        return self.agents[key].run(message,context),key
supervisor=HRSupervisor()
