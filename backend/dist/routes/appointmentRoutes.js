"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
const express_1 = __importDefault(require("express"));
const database_1 = require("../config/database");
const authMiddleware_1 = require("../middleware/authMiddleware");
const router = express_1.default.Router();
// Get my appointments
router.get('/my-appointments', authMiddleware_1.authMiddleware, async (req, res) => {
    try {
        const [appointments] = await database_1.pool.execute(`SELECT a.*, d.name as doctorName, dep.name as department 
       FROM appointments a
       JOIN users d ON a.doctor_id = d.id
       JOIN departments dep ON a.department_id = dep.id
       WHERE a.patient_id = ?
       ORDER BY a.date DESC`, [req.user.userId]);
        res.json(appointments);
    }
    catch (error) {
        res.status(500).json({ error: 'Failed to fetch appointments' });
    }
});
// Book appointment
router.post('/book', authMiddleware_1.authMiddleware, async (req, res) => {
    try {
        const { doctorId, departmentId, date, time } = req.body;
        const [result] = await database_1.pool.execute('INSERT INTO appointments (patient_id, doctor_id, department_id, date, time, status) VALUES (?, ?, ?, ?, ?, ?)', [req.user.userId, doctorId, departmentId || 1, date, time, 'pending']);
        res.status(201).json({ id: result.insertId, message: 'Appointment booked successfully' });
    }
    catch (error) {
        res.status(500).json({ error: 'Failed to book appointment' });
    }
});
// Get doctor's appointments
router.get('/doctor-appointments', authMiddleware_1.authMiddleware, async (req, res) => {
    try {
        const [appointments] = await database_1.pool.execute(`SELECT a.*, p.name as patientName 
       FROM appointments a
       JOIN users p ON a.patient_id = p.id
       WHERE a.doctor_id = ?
       ORDER BY a.date DESC`, [req.user.userId]);
        res.json(appointments);
    }
    catch (error) {
        res.status(500).json({ error: 'Failed to fetch appointments' });
    }
});
// Update appointment status
router.patch('/:id/status', authMiddleware_1.authMiddleware, async (req, res) => {
    try {
        const { status } = req.body;
        await database_1.pool.execute('UPDATE appointments SET status = ? WHERE id = ?', [status, req.params.id]);
        res.json({ message: 'Status updated successfully' });
    }
    catch (error) {
        res.status(500).json({ error: 'Failed to update status' });
    }
});
exports.default = router;
