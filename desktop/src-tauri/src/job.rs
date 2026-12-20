//! Prozessbaum-Aufsicht: Unter Windows landet der CAD-Dienst samt CAD-Worker in einem Job-Objekt.
//! - Schließt der Rahmen (auch durch Absturz), beendet Windows den ganzen Baum (KILL_ON_JOB_CLOSE).
//! - Jeder Prozess im Baum hat eine Speichergrenze; überschreitet der Worker sie, scheitert die Anforderung,
//!   der Dienst meldet WORKER_CRASHED und startet den Worker neu – die App bleibt bedienbar.

/// Speichergrenze je Prozess: Hälfte des physischen Speichers, höchstens 8 GiB, mindestens 1 GiB.
pub fn process_memory_limit(physical_bytes: u64) -> u64 {
    const GIB: u64 = 1024 * 1024 * 1024;
    (physical_bytes / 2).clamp(GIB, 8 * GIB)
}

#[cfg(windows)]
mod imp {
    use std::os::windows::io::AsRawHandle;
    use std::process::Child;

    use windows_sys::Win32::Foundation::{CloseHandle, HANDLE};
    use windows_sys::Win32::System::JobObjects::{
        AssignProcessToJobObject, CreateJobObjectW, JobObjectExtendedLimitInformation,
        SetInformationJobObject, JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE, JOB_OBJECT_LIMIT_PROCESS_MEMORY,
    };
    use windows_sys::Win32::System::SystemInformation::{GlobalMemoryStatusEx, MEMORYSTATUSEX};

    pub struct Job {
        handle: HANDLE,
        pub memory_limit: u64,
    }

    // Das Handle gehört allein diesem Objekt; Windows-Handles dürfen threadübergreifend benutzt werden.
    unsafe impl Send for Job {}
    unsafe impl Sync for Job {}

    fn physical_memory() -> u64 {
        let mut st: MEMORYSTATUSEX = unsafe { std::mem::zeroed() };
        st.dwLength = std::mem::size_of::<MEMORYSTATUSEX>() as u32;
        if unsafe { GlobalMemoryStatusEx(&mut st) } != 0 {
            st.ullTotalPhys
        } else {
            8 * 1024 * 1024 * 1024
        }
    }

    impl Job {
        pub fn new() -> std::io::Result<Job> {
            let handle = unsafe { CreateJobObjectW(std::ptr::null(), std::ptr::null()) };
            if handle.is_null() {
                return Err(std::io::Error::last_os_error());
            }
            let memory_limit = super::process_memory_limit(physical_memory());
            let mut info: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = unsafe { std::mem::zeroed() };
            info.BasicLimitInformation.LimitFlags =
                JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_PROCESS_MEMORY;
            info.ProcessMemoryLimit = memory_limit as usize;
            let ok = unsafe {
                SetInformationJobObject(
                    handle,
                    JobObjectExtendedLimitInformation,
                    &info as *const _ as *const core::ffi::c_void,
                    std::mem::size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32,
                )
            };
            if ok == 0 {
                let e = std::io::Error::last_os_error();
                unsafe { CloseHandle(handle) };
                return Err(e);
            }
            Ok(Job {
                handle,
                memory_limit,
            })
        }

        pub fn assign(&self, child: &Child) -> std::io::Result<()> {
            let ok =
                unsafe { AssignProcessToJobObject(self.handle, child.as_raw_handle() as HANDLE) };
            if ok == 0 {
                return Err(std::io::Error::last_os_error());
            }
            Ok(())
        }
    }

    impl Drop for Job {
        fn drop(&mut self) {
            unsafe { CloseHandle(self.handle) };
        }
    }
}

#[cfg(not(windows))]
mod imp {
    use std::process::Child;

    pub struct Job {
        pub memory_limit: u64,
    }

    impl Job {
        pub fn new() -> std::io::Result<Job> {
            Ok(Job { memory_limit: 0 })
        }
        pub fn assign(&self, _child: &Child) -> std::io::Result<()> {
            Ok(())
        }
    }
}

pub use imp::Job;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn memory_limit_is_half_clamped() {
        const GIB: u64 = 1024 * 1024 * 1024;
        assert_eq!(process_memory_limit(32 * GIB), 8 * GIB);
        assert_eq!(process_memory_limit(8 * GIB), 4 * GIB);
        assert_eq!(process_memory_limit(GIB), GIB);
    }

    #[cfg(windows)]
    #[test]
    fn closing_job_kills_process_tree() {
        use std::process::Command;
        use std::time::{Duration, Instant};
        // Eltern-cmd startet ein Kind (ping als Langläufer); beide müssen mit dem Job enden.
        let job = Job::new().expect("Job");
        let mut child = Command::new("cmd")
            .args(["/C", "ping -n 60 127.0.0.1 >NUL"])
            .spawn()
            .expect("cmd");
        job.assign(&child).expect("assign");
        std::thread::sleep(Duration::from_millis(300));
        drop(job);
        let t0 = Instant::now();
        loop {
            if child.try_wait().expect("wait").is_some() {
                break;
            }
            assert!(
                t0.elapsed() < Duration::from_secs(5),
                "Prozess lebt nach Schließen des Jobs weiter"
            );
            std::thread::sleep(Duration::from_millis(50));
        }
    }
}
