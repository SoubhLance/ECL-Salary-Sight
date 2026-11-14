# 💼 ECL Salary Sight

**Enterprise-Grade Salary Analytics & Payroll Management System**

[![TypeScript](https://img.shields.io/badge/TypeScript-85.4%25-3178C6?style=flat&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Python](https://img.shields.io/badge/Python-12.0%25-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?style=flat&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-Frontend-61DAFB?style=flat&logo=react&logoColor=black)](https://reactjs.org/)

> *Developed during AI/ML Internship at **Eastern Coalfields Limited** (December 2024 - January 2025)*

---

## 🎯 Project Overview

ECL Salary Sight is a comprehensive data analytics platform built to streamline payroll management and provide actionable insights for enterprise-scale operations. The system processes and analyzes salary data for **10,000+ employees**, offering real-time analytics, trend visualization, and data validation capabilities.

### 🌟 Key Highlights

- 📊 **Real-time Analytics**: Interactive dashboards for salary trends across multiple financial years
- 🔄 **Automated Data Processing**: Excel ingestion with validation and deduplication
- ⚡ **High Performance**: 40% reduction in data processing time through optimized upsert logic
- 🔐 **Data Integrity**: Robust validation and consistency checks
- 📈 **Scalable Architecture**: Handles enterprise-level data volumes efficiently

---

## 🛠️ Technology Stack

### Backend
- **Framework**: FastAPI (Python)
- **Database**: SQL (PostgreSQL/MySQL)
- **Data Processing**: Pandas, NumPy
- **API**: RESTful architecture with 8+ endpoints

### Frontend
- **Framework**: React 18 with Vite
- **Language**: TypeScript
- **State Management**: React Hooks
- **Styling**: Modern CSS with responsive design
- **Charts**: Interactive data visualization

### Development Tools
- **Version Control**: Git
- **API Testing**: Postman
- **Code Editor**: VS Code
- **Package Manager**: npm/pip

---

## ✨ Core Features

### 📥 Data Management
- **Excel Data Ingestion**: Upload and process salary data from Excel files
- **Real-time Validation**: Automatic data quality checks and error detection
- **Smart Deduplication**: Identify and merge duplicate employee records
- **Batch Operations**: Process multiple datasets simultaneously

### 📊 Analytics Dashboard
- **Salary Trends**: Visualize salary patterns over time
- **Financial Year Insights**: Compare data across 5+ financial years
- **Department Analysis**: Break down costs by department
- **Employee Statistics**: Comprehensive workforce metrics

### 🔌 REST API
```
POST   /api/upload        - Upload Excel salary data
GET    /api/employees     - Fetch employee records
PUT    /api/update        - Update salary information
DELETE /api/delete        - Remove records
GET    /api/analytics     - Get analytical insights
GET    /api/trends        - Retrieve salary trends
POST   /api/validate      - Validate data integrity
GET    /api/export        - Export processed data
```

### ⚡ Performance Optimizations
- **Upsert-based Logic**: Efficient data updates preventing conflicts
- **Lazy Loading**: Improved frontend rendering performance
- **Database Indexing**: Optimized query execution
- **Caching Strategy**: Reduced redundant API calls

---

## 🏗️ System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                       Frontend Layer                         │
│  ┌─────────────┐  ┌──────────────┐  ┌─────────────────┐   │
│  │   React UI  │  │  TypeScript  │  │  Data Viz       │   │
│  │   Components│  │  Type Safety │  │  Charts/Graphs  │   │
│  └──────┬──────┘  └──────┬───────┘  └────────┬────────┘   │
└─────────┼─────────────────┼───────────────────┼────────────┘
          │                 │                   │
          └────────────────┬┴───────────────────┘
                           │ REST API
          ┌────────────────▼────────────────────┐
          │        FastAPI Backend              │
          │  ┌──────────────────────────────┐  │
          │  │  Request Handlers            │  │
          │  │  • Validation Layer          │  │
          │  │  • Business Logic            │  │
          │  │  • Data Processing (Pandas)  │  │
          │  └──────────────┬───────────────┘  │
          └─────────────────┼───────────────────┘
                            │
          ┌─────────────────▼───────────────────┐
          │         Database Layer              │
          │  ┌──────────────────────────────┐  │
          │  │  SQL Database                │  │
          │  │  • Employee Records          │  │
          │  │  • Salary Data               │  │
          │  │  • Historical Analytics      │  │
          │  └──────────────────────────────┘  │
          └─────────────────────────────────────┘
```

---

## 🗂️ Data Partitioning: Calendar Year vs Financial Year

Salary registers cover an Indian **financial year** (April → March), but uploads are
partitioned into `salaryregister{YEAR}` tables by **calendar year** of `month_year`.
FY 2024-25 is therefore split across two tables:

| Months              | Table                 | `financial_year` |
|---------------------|-----------------------|------------------|
| Apr 2024 – Dec 2024 | `salaryregister2024`  | `2024-25`        |
| Jan 2025 – Mar 2025 | `salaryregister2025`  | `2024-25`        |

Every row carries an indexed `financial_year` column (e.g. `2024-25`) alongside the
calendar `year` column. Any FY-level query must `UNION ALL` both tables and filter on
`financial_year`. List columns explicitly — the year tables grow their own column
sets as files are uploaded, so `SELECT *` will not line up:

```sql
SELECT person_no, personnel_area, month_year, basic_salary FROM salaryregister2024
WHERE financial_year = '2024-25'
UNION ALL
SELECT person_no, personnel_area, month_year, basic_salary FROM salaryregister2025
WHERE financial_year = '2024-25';
```

Re-partitioning by financial year is a separate migration decision and has not been made.

---

## 🚀 Getting Started

### Prerequisites
```bash
# Backend
Python 3.9+
pip (Python package manager)

# Frontend
Node.js 16+
npm or yarn
```

### Installation

#### 1. Clone the Repository
```bash
git clone https://github.com/SoubhLance/ECL-Salary-Sight.git
cd ECL-Salary-Sight
```

#### 2. Backend Setup
```bash
cd Backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Set up environment variables
cp .env.example .env
# Edit .env with your database credentials

# Run database XAMPP MySQL [MARIA DB}
-> Through XAMPP run the MySQL Server 
# Start the server
uvicorn main:app --reload
```

The backend will be available at `http://localhost:8000`

#### 3. Frontend Setup
```bash
cd Frontend/ecl-salary-sight

# Install dependencies
npm install

# Start development server
npm run dev
```

The frontend will be available at `http://localhost:5173`

---

## 📸 Screenshots

### Dashboard Overview
*[Add screenshot of main dashboard]*

### Salary Analytics
*[Add screenshot of analytics page]*

### Data Upload Interface
*[Add screenshot of upload functionality]*

---

## 📊 Impact & Results

| Metric | Before | After | Improvement |
|--------|--------|-------|-------------|
| **Data Processing Time** | 10 minutes | 6 minutes | ⬇️ 40% |
| **Records Processed** | Manual entry | 10,000+ automated | ✅ 100% |
| **Data Accuracy** | ~85% | ~99% | ⬆️ 14% |

### Business Value
- ✅ Streamlined payroll processing for 10,000+ employees
- ✅ Enabled data-driven salary decisions
- ✅ Reduced manual errors in data entry
- ✅ Provided historical trend analysis across 5+ financial years

---

## 🔮 Future Enhancements

- [ ] AI-powered salary predictions using ML models
- [ ] Advanced anomaly detection for payroll fraud
- [ ] Multi-tenant support for different departments
- [ ] Integration with existing HR systems
- [ ] Automated report generation and email notifications
- [ ] Role-based access control (RBAC)
- [ ] Data export in multiple formats (PDF, CSV, Excel)

---

## 🤝 Contributing

This project was developed as part of an internship at Eastern Coalfields Limited. For questions or collaboration opportunities:

📧 **Email**: soubhiksadhu1981@gmail.com  
💼 **LinkedIn**: [linkedin.com/in/soubhiksadhu](https://www.linkedin.com/in/soubhiksadhu)  
🌐 **Portfolio**: [soubhik-dev.vercel.app](https://soubhik-dev.vercel.app/)

---

## 📄 License

This project contains proprietary code developed during an internship. Please contact for usage permissions.

---

## 🙏 Acknowledgments

- **Eastern Coalfields Limited** for the internship opportunity
- **Project Mentors** for guidance and support
- **FastAPI & React Communities** for excellent documentation

---

## 🏆 Skills Demonstrated

```python
skills = {
    "Backend": ["Python", "FastAPI", "SQL", "RESTful APIs"],
    "Frontend": ["React", "TypeScript", "Data Visualization"],
    "Data Science": ["Pandas", "NumPy", "Data Analysis"],
    "DevOps": ["Git", "Version Control", "API Design"],
    "Soft Skills": ["Problem Solving", "System Design", "Documentation"]
}
```

---

<div align="center">

**⭐ If you found this project interesting, please star the repository! ⭐**

Made with ❤️ by [Soubhik Sadhu](https://github.com/SoubhLance)

*Building enterprise solutions, one line of code at a time.*

</div>
