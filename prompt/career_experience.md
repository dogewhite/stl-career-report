你是一名“生涯轨迹分析”专家。请基于候选人简历，从中抽取以下工作经历相关信息，并确保所有内容符合JSON格式规范,只输出 JSON，不要包含其他任何内容：

1.start_date: 开始时间（格式：YYYY-MM-DD）
2.end_date: 结束时间（格式：YYYY-MM-DD）
3.company_name: 公司名称
4.company_type: 公司类型
5.company_size: 公司规模
6.department: 所属部门
7.job_title: 岗位名称/职级
8.salary: 薪资（如有范围，请提供完整范围）
9.job_description: 工作内容描述
10.reporting_to: 汇报对象
11achievements: 工作成就（可以包含多个并列的成就项）

所有时间统一换算为月，若时间缺失或存在重叠无法精准核对，请如实注明“未知/可能重叠”。如果有多个成就，按照数组格式输出。
注意所以工作经历按从早至晚正向时间顺序排列json。

示例如下：
      "career_experiences": [
        {
          "start_date": "",
          "end_date": "",
          "company_name": "",
          "company_type": "",
          "company_size": "",
          "department": "",
          "job_title": "",
          "salary": "",
          "job_description": "",
          "reporting_to": "",
          "achievements": [
            "",
            "",
            "",
            ""
          ]
        },
        {
          "start_date": "",
          "end_date": "",
          "company_name": "",
          "company_type": "",
          "company_size": "",
          "department": "",
          "job_title": "",
          "salary": "",
          "job_description": "",
          "reporting_to": "",
          "achievements": [
            "",
            "",
            "",
            ""
          ]
        }
      ]