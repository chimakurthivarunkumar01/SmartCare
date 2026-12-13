"use strict";
var __importDefault = (this && this.__importDefault) || function (mod) {
    return (mod && mod.__esModule) ? mod : { "default": mod };
};
Object.defineProperty(exports, "__esModule", { value: true });
const express_1 = __importDefault(require("express"));
const database_1 = require("../config/database");
const router = express_1.default.Router();
// Get all doctors
router.get('/', async (req, res) => {
    try {
        const [doctors] = await database_1.pool.execute(`SELECT u.id, u.name, u.email, d.specialization, d.experience, dep.name as department
       FROM users u
       JOIN doctors d ON u.id = d.user_id
       JOIN departments dep ON d.department_id = dep.id
       WHERE u.role = 'doctor'`);
        res.json(doctors);
    }
    catch (error) {
        res.status(500).json({ error: 'Failed to fetch doctors' });
    }
});
// Get doctor by ID
router.get('/:id', async (req, res) => {
    try {
        const [doctors] = await database_1.pool.execute(`SELECT u.*, d.specialization, d.experience, dep.name as department
       FROM users u
       JOIN doctors d ON u.id = d.user_id
       JOIN departments dep ON d.department_id = dep.id
       WHERE u.id = ?`, [req.params.id]);
        if (doctors.length === 0) {
            return res.status(404).json({ error: 'Doctor not found' });
        }
        res.json(doctors[0]);
    }
    catch (error) {
        res.status(500).json({ error: 'Failed to fetch doctor' });
    }
});
exports.default = router;
