// Smooth scrolling for navigation links
document.querySelectorAll('a[href^="#"]').forEach(anchor => {
    anchor.addEventListener('click', function (e) {
        e.preventDefault();
        const target = document.querySelector(this.getAttribute('href'));
        if (target) {
            target.scrollIntoView({
                behavior: 'smooth',
                block: 'start'
            });
        }
    });
});

// Navbar background on scroll
window.addEventListener('scroll', () => {
    const navbar = document.querySelector('.navbar');
    if (window.scrollY > 100) {
        navbar.style.background = 'rgba(10, 14, 39, 0.98)';
        navbar.style.boxShadow = '0 5px 20px rgba(0, 212, 255, 0.1)';
    } else {
        navbar.style.background = 'rgba(10, 14, 39, 0.95)';
        navbar.style.boxShadow = 'none';
    }
});

// Intersection Observer for fade-in animations
const observerOptions = {
    threshold: 0.1,
    rootMargin: '0px 0px -100px 0px'
};

const observer = new IntersectionObserver((entries) => {
    entries.forEach(entry => {
        if (entry.isIntersecting) {
            entry.target.style.opacity = '1';
            entry.target.style.transform = 'translateY(0)';
        }
    });
}, observerOptions);

// Observe feature cards
document.querySelectorAll('.feature-card').forEach((card, index) => {
    card.style.opacity = '0';
    card.style.transform = 'translateY(30px)';
    card.style.transition = `all 0.6s ease ${index * 0.1}s`;
    observer.observe(card);
});

// Observe steps
document.querySelectorAll('.step').forEach((step, index) => {
    step.style.opacity = '0';
    step.style.transform = 'translateY(30px)';
    step.style.transition = `all 0.6s ease ${index * 0.15}s`;
    observer.observe(step);
});

// Button click handlers (placeholder for actual functionality)
document.querySelectorAll('.btn-primary, .btn-cta').forEach(btn => {
    btn.addEventListener('click', () => {
        alert('Booking system coming soon! This is a demo homepage.');
    });
});

document.querySelectorAll('.btn-login').forEach(btn => {
    btn.addEventListener('click', () => {
        alert('Patient login page coming soon!');
    });
});

document.querySelectorAll('.btn-signup').forEach(btn => {
    btn.addEventListener('click', () => {
        alert('Doctor login page coming soon!');
    });
});

// Parallax effect for hero section
window.addEventListener('scroll', () => {
    const scrolled = window.pageYOffset;
    const hero = document.querySelector('.hero');
    if (hero) {
        hero.style.transform = `translateY(${scrolled * 0.5}px)`;
    }
});

// Add floating animation to feature icons
document.querySelectorAll('.feature-icon').forEach((icon, index) => {
    icon.style.animation = `float 3s ease-in-out ${index * 0.2}s infinite`;
});

// Add CSS for float animation dynamically
const style = document.createElement('style');
style.textContent = `
    @keyframes float {
        0%, 100% { transform: translateY(0px); }
        50% { transform: translateY(-10px); }
    }
`;
document.head.appendChild(style);

console.log('MediCare Plus - Hospital Appointment System loaded successfully!');


// Toggle Side Menu
function toggleMenu() {
    const sideMenu = document.getElementById('sideMenu');
    sideMenu.classList.toggle('active');
}

// Close menu when clicking outside
document.addEventListener('click', (e) => {
    const sideMenu = document.getElementById('sideMenu');
    const menuToggle = document.querySelector('.menu-toggle');
    
    if (sideMenu && !sideMenu.contains(e.target) && e.target !== menuToggle) {
        sideMenu.classList.remove('active');
    }
});

// Change Language
function changeLanguage(lang) {
    console.log('Language changed to:', lang);
}

// Change Country
function changeCountry(country) {
    console.log('Country changed to:', country);
}

// Handle Contact Form
function handleContactForm(event) {
    event.preventDefault();
    const name = event.target.querySelector('input[type="text"]').value;
    const email = event.target.querySelector('input[type="email"]').value;
    
    if (name && email) {
        // Show success message
        const successDiv = document.createElement('div');
        successDiv.innerHTML = `
            <div style="background: #d4edda; color: #155724; padding: 1rem; border-radius: 8px; margin-top: 1rem;">
                ✅ Thank you ${name}! Your message has been sent successfully. We'll get back to you within 24 hours.
            </div>
        `;
        event.target.appendChild(successDiv);
        event.target.reset();
        
        setTimeout(() => {
            successDiv.remove();
        }, 5000);
    }
}

// Scroll to Section
function scrollToSection(sectionId) {
    const section = document.getElementById(sectionId);
    if (section) {
        section.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
}

// Handle Patient Login
function handlePatientLogin(event) {
    event.preventDefault();
    const email = event.target.querySelector('input[type="email"]').value;
    const password = event.target.querySelector('input[type="password"]').value;
    
    if (email && password) {
        alert('Login successful! Redirecting to patient dashboard...');
        setTimeout(() => {
            window.location.href = 'patient-dashboard.html';
        }, 500);
    } else {
        alert('Please enter email and password');
    }
}

// Handle Doctor Login
function handleDoctorLogin(event) {
    event.preventDefault();
    const email = event.target.querySelector('input[type="text"]').value;
    const password = event.target.querySelector('input[type="password"]').value;
    
    if (email && password) {
        alert('Login successful! Redirecting to doctor dashboard...');
        setTimeout(() => {
            window.location.href = 'patient-dashboard.html'; // Using same dashboard for demo
        }, 500);
    } else {
        alert('Please enter credentials');
    }
}

// Gallery Image Lazy Loading
document.addEventListener('DOMContentLoaded', () => {
    const images = document.querySelectorAll('.gallery-item img, .doctor-card img');
    
    const imageObserver = new IntersectionObserver((entries, observer) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                const img = entry.target;
                img.style.opacity = '0';
                img.style.transition = 'opacity 0.5s';
                
                img.onload = () => {
                    img.style.opacity = '1';
                };
                
                observer.unobserve(img);
            }
        });
    });
    
    images.forEach(img => imageObserver.observe(img));
});

console.log('MediCare Plus - Enhanced version loaded successfully!');

// Update doctors based on department selection
function updateDoctors(department) {
    const doctorSelect = document.getElementById('doctorSelect');
    doctorSelect.innerHTML = '<option value="">Select Doctor</option>';
    
    const doctors = {
        cardiology: [
            'Dr. Sarah Johnson - Cardiologist',
            'Dr. Robert Smith - Heart Surgeon',
            'Dr. Maria Garcia - Interventional Cardiologist'
        ],
        neurology: [
            'Dr. Michael Chen - Neurologist',
            'Dr. Lisa Wang - Neurosurgeon',
            'Dr. David Brown - Pediatric Neurologist'
        ],
        pediatrics: [
            'Dr. Emily Rodriguez - Pediatrician',
            'Dr. James Wilson - Pediatric Surgeon',
            'Dr. Anna Thompson - Child Psychologist'
        ],
        orthopedics: [
            'Dr. John Davis - Orthopedic Surgeon',
            'Dr. Susan Miller - Sports Medicine',
            'Dr. Kevin Lee - Joint Replacement Specialist'
        ],
        dermatology: [
            'Dr. Rachel Green - Dermatologist',
            'Dr. Mark Taylor - Cosmetic Dermatologist',
            'Dr. Jennifer White - Pediatric Dermatologist'
        ],
        general: [
            'Dr. Thomas Anderson - General Practitioner',
            'Dr. Linda Johnson - Family Medicine',
            'Dr. Paul Martinez - Internal Medicine'
        ]
    };
    
    if (doctors[department]) {
        doctors[department].forEach(doctor => {
            const option = document.createElement('option');
            option.value = doctor;
            option.textContent = doctor;
            doctorSelect.appendChild(option);
        });
    }
}

// Handle appointment booking
function handleAppointmentBooking(event) {
    event.preventDefault();
    
    const name = event.target.querySelector('input[type="text"]').value;
    const phone = event.target.querySelector('input[type="tel"]').value;
    const email = event.target.querySelector('input[type="email"]').value;
    const department = event.target.querySelector('select').value;
    const doctor = document.getElementById('doctorSelect').value;
    const date = event.target.querySelector('input[type="date"]').value;
    const time = event.target.querySelectorAll('select')[2].value;
    
    if (name && phone && email && department && doctor && date && time) {
        // Show success message
        const successDiv = document.createElement('div');
        successDiv.innerHTML = `
            <div style="background: #d4edda; color: #155724; padding: 2rem; border-radius: 15px; margin-top: 2rem; text-align: center;">
                <h3>🎉 Appointment Booked Successfully!</h3>
                <p><strong>Patient:</strong> ${name}</p>
                <p><strong>Doctor:</strong> ${doctor}</p>
                <p><strong>Date:</strong> ${date} at ${time}</p>
                <p><strong>Department:</strong> ${department.charAt(0).toUpperCase() + department.slice(1)}</p>
                <p style="margin-top: 1rem; font-style: italic;">You will receive a confirmation email shortly. Please arrive 15 minutes before your appointment.</p>
            </div>
        `;
        
        const formCard = event.target.closest('.form-card');
        formCard.appendChild(successDiv);
        
        // Reset form
        event.target.reset();
        document.getElementById('doctorSelect').innerHTML = '<option value="">Select Doctor</option>';
        
        // Remove success message after 8 seconds
        setTimeout(() => {
            successDiv.remove();
        }, 8000);
    } else {
        // Show error message
        const errorDiv = document.createElement('div');
        errorDiv.innerHTML = `
            <div style="background: #f8d7da; color: #721c24; padding: 1rem; border-radius: 8px; margin-top: 1rem;">
                ❌ Please fill in all required fields marked with *
            </div>
        `;
        event.target.appendChild(errorDiv);
        
        setTimeout(() => {
            errorDiv.remove();
        }, 3000);
    }
}

console.log('Appointment booking system loaded successfully!');