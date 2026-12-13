// Native process limits. Fail closed when the platform cannot enforce them.
// Windows: Job Object committed-memory limit; Linux: virtual address-space limit.
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#elif defined(__linux__)
#include <sys/resource.h>
#include <sched.h>
#endif
inline void enforce_native_limits(){
  constexpr uint64_t limit=9000000000ull;
#ifdef _WIN32
  DWORD_PTR process=0,system=0;
  if(!GetProcessAffinityMask(GetCurrentProcess(),&process,&system)||!process)
    throw std::runtime_error("cannot read CPU affinity");
  DWORD_PTR first=process & (~process+1);
  if(!SetProcessAffinityMask(GetCurrentProcess(),first))throw std::runtime_error("cannot pin CPU");
  HANDLE job=CreateJobObjectW(nullptr,nullptr);
  if(!job)throw std::runtime_error("cannot create memory-limit job");
  JOBOBJECT_EXTENDED_LIMIT_INFORMATION info{};
  info.BasicLimitInformation.LimitFlags=JOB_OBJECT_LIMIT_PROCESS_MEMORY;
  info.ProcessMemoryLimit=SIZE_T(limit);
  if(!SetInformationJobObject(job,JobObjectExtendedLimitInformation,&info,sizeof(info)) ||
     !AssignProcessToJobObject(job,GetCurrentProcess())){
    CloseHandle(job);throw std::runtime_error("cannot enforce memory cap (existing job or OS restriction)");
  }
  // Keep handle open until process exit.
#elif defined(__linux__)
  cpu_set_t allowed,one; CPU_ZERO(&allowed);CPU_ZERO(&one);
  if(sched_getaffinity(0,sizeof(allowed),&allowed))throw std::runtime_error("cannot read CPU affinity");
  int i=0;while(i<CPU_SETSIZE&&!CPU_ISSET(i,&allowed))++i;
  if(i==CPU_SETSIZE)throw std::runtime_error("no eligible CPU");
  CPU_SET(i,&one);if(sched_setaffinity(0,sizeof(one),&one))throw std::runtime_error("cannot pin CPU");
  struct rlimit r{};if(getrlimit(RLIMIT_AS,&r))throw std::runtime_error("cannot read memory cap");
  if(r.rlim_cur==RLIM_INFINITY||r.rlim_cur>limit){r.rlim_cur=limit;if(setrlimit(RLIMIT_AS,&r))throw std::runtime_error("cannot enforce memory cap");}
#else
  throw std::runtime_error("resource enforcement supported on x64 Windows and Linux only");
#endif
}
